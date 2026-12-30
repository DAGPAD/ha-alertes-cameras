"""Watch the cameras and send the alerts."""

from __future__ import annotations

import asyncio
import logging
from collections import OrderedDict
from datetime import datetime, timedelta
from typing import Any
from uuid import uuid4

from homeassistant.components.camera import async_get_image
from homeassistant.components.http.auth import async_sign_path
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import STATE_ON, STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import CALLBACK_TYPE, Event, HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.event import (
    async_track_point_in_utc_time,
    async_track_state_change_event,
)
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util
from homeassistant.util import slugify

from .alarm import AlarmRoutines
from .const import (
    ACTION_PAUSE,
    ALWAYS,
    ARMED_MODES,
    DISARMED,
    DOMAIN,
    IGNORED_KINDS,
    LEVELS,
    MESSAGES,
    MODES,
    PANEL_PATH,
    SIGNAL_UPDATE,
)
from .presence.engine import PresenceEngine
from .rules import default_rule, in_schedule, level_for, merge_rule

_LOGGER = logging.getLogger(__name__)

FOREVER = "forever"
HISTORY_SIZE = 50
IMAGES_SIZE = 20
IMAGE_TIMEOUT = 5
# Sharpest pictures first.
STREAMS = ("snapshots", "main", "snapshots_sub", "sub")


class AlertEngine:
    """All the settings and the logic of the alerts."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        """Prepare the engine."""
        self.hass = hass
        self.entry = entry
        self._store: Store[dict[str, Any]] = Store(hass, 1, DOMAIN)
        self.alarm: str | None = None
        self.phones: list[str] = []
        self.cameras: dict[str, dict[str, Any]] = {}
        self.rules: dict[str, dict[str, Any]] = {}
        self.paused_until: str | None = None
        self.history: list[dict[str, Any]] = []
        self.images: OrderedDict[str, tuple[str, bytes]] = OrderedDict()
        self.routines = AlarmRoutines(self)
        self.presence = PresenceEngine(self)
        self._last_mode: str | None = None
        self._last_sent: dict[str, tuple[datetime, int]] = {}
        self._detections: dict[str, er.RegistryEntry] = {}
        self._unsub_states: CALLBACK_TYPE | None = None
        self._unsub_pause: CALLBACK_TYPE | None = None

    # ---------- Life cycle ----------

    async def async_load(self) -> None:
        """Read the saved settings."""
        await self.presence.async_load()
        data = await self._store.async_load()
        if data is None:
            alarms = self.alarm_options()
            self.alarm = alarms[0]["entity_id"] if len(alarms) == 1 else None
            return
        self.alarm = data["alarm"]
        self.phones = data["phones"]
        self.cameras = data["cameras"]
        self.rules = data["rules"]
        self.paused_until = data["paused_until"]
        self.history = data["history"]
        self._last_mode = data["last_mode"]
        # Missing in the settings saved before version 2.
        self.routines.load(data.get("routines", {}))

    @callback
    def async_start(self) -> None:
        """Start to watch the cameras."""
        for event in (er.EVENT_ENTITY_REGISTRY_UPDATED, dr.EVENT_DEVICE_REGISTRY_UPDATED):
            self.entry.async_on_unload(
                self.hass.bus.async_listen(event, self._registry_changed)
            )
        self.entry.async_on_unload(
            self.hass.bus.async_listen(
                "mobile_app_notification_action", self._phone_action
            )
        )
        self._track()
        self._schedule_resume()
        self.routines.refresh()
        self.presence.async_start()

    async def async_stop(self) -> None:
        """Stop and save."""
        self.routines.stop()
        await self.presence.async_stop()
        for unsub in (self._unsub_states, self._unsub_pause):
            if unsub:
                unsub()
        self._unsub_states = self._unsub_pause = None
        await self._store.async_save(self._data())

    def _data(self) -> dict[str, Any]:
        return {
            "alarm": self.alarm,
            "phones": self.phones,
            "cameras": self.cameras,
            "rules": self.rules,
            "paused_until": self.paused_until,
            "history": self.history,
            "last_mode": self._last_mode,
            "routines": self.routines.config,
        }

    @callback
    def _changed(self) -> None:
        """Save soon and refresh the screens."""
        self._store.async_delay_save(self._data, 1)
        async_dispatcher_send(self.hass, SIGNAL_UPDATE)

    @callback
    def _registry_changed(self, event: Event) -> None:
        """Follow cameras that are added, renamed or removed."""
        entity_id = event.data.get("entity_id")
        if entity_id and not entity_id.startswith(("binary_sensor.", "camera.")):
            return
        self._track()
        async_dispatcher_send(self.hass, SIGNAL_UPDATE)

    @callback
    def _track(self) -> None:
        """Listen to every detection and to the alarm."""
        if self._unsub_states:
            self._unsub_states()
        self._detections = {
            entry.entity_id: entry
            for entry in er.async_get(self.hass).entities.values()
            if entry.platform == "reolink"
            and entry.domain == "binary_sensor"
            and entry.device_id
            and not entry.disabled_by
            and self.kind(entry) not in IGNORED_KINDS
        }
        watched = list(self._detections)
        if self.alarm:
            watched.append(self.alarm)
        self._unsub_states = async_track_state_change_event(
            self.hass, watched, self._state_changed
        )
        self._remember_mode()

    @staticmethod
    def kind(entry: er.RegistryEntry) -> str:
        """Return the type of a detection."""
        return entry.translation_key or entry.original_device_class or "motion"

    # ---------- Alarm ----------

    def alarm_options(self) -> list[dict[str, str]]:
        """List the alarms of the house."""
        return [
            {"entity_id": state.entity_id, "name": state.name}
            for state in self.hass.states.async_all("alarm_control_panel")
        ]

    @property
    def modes(self) -> list[str]:
        """List the modes that the chosen alarm has."""
        if not self.alarm:
            return [ALWAYS]
        state = self.hass.states.get(self.alarm)
        features = (state and state.attributes.get("supported_features")) or 0
        armed = [mode for mode, bit in ARMED_MODES.items() if int(features) & bit]
        # Without this information, show the usual modes.
        return [DISARMED, *(armed or ["armed_home", "armed_away", "armed_night"])]

    @property
    def mode(self) -> str | None:
        """Return the alarm mode that decides the level."""
        if not self.alarm:
            return ALWAYS
        state = self.hass.states.get(self.alarm)
        if state is None:
            return self._last_mode
        if state.state in MODES:
            return state.state
        if state.state == "arming":
            # People are still leaving the house.
            return DISARMED
        if state.state in ("pending", "triggered"):
            arm_mode = state.attributes.get("arm_mode")
            if arm_mode in ARMED_MODES:
                return arm_mode
        return self._last_mode

    @callback
    def _remember_mode(self) -> None:
        """Keep the last real mode for the moments when the alarm has none."""
        state = self.hass.states.get(self.alarm) if self.alarm else None
        if state and state.state in MODES and state.state != self._last_mode:
            self._last_mode = state.state
            self._store.async_delay_save(self._data, 1)

    # ---------- Cameras and phones ----------

    def rule(self, entry: er.RegistryEntry) -> dict[str, Any]:
        """Return the settings of a detection."""
        return merge_rule(default_rule(self.kind(entry)), self.rules.get(entry.id, {}))

    def camera(self, device_id: str) -> dict[str, Any]:
        """Return the settings of a camera."""
        return {
            "enabled": True,
            "photo": True,
            "photo_entity": None,
            **self.cameras.get(device_id, {}),
        }

    def camera_name(self, device_id: str) -> str:
        """Return the name of a camera."""
        device = dr.async_get(self.hass).async_get(device_id)
        return (device and (device.name_by_user or device.name)) or "Caméra"

    def photo_entities(self, device_id: str) -> list[er.RegistryEntry]:
        """List the picture sources of a camera, the best one first."""

        def rank(entry: er.RegistryEntry) -> int:
            for index, stream in enumerate(STREAMS):
                if entry.unique_id.endswith(f"_{stream}"):
                    # "snapshots_sub" also ends with "_sub".
                    if stream == "sub" and entry.unique_id.endswith("snapshots_sub"):
                        continue
                    return index
            return len(STREAMS)

        entries = er.async_entries_for_device(er.async_get(self.hass), device_id)
        return sorted((e for e in entries if e.domain == "camera"), key=rank)

    def photo_entity(self, device_id: str) -> str | None:
        """Return the picture source to use."""
        options = [entry.entity_id for entry in self.photo_entities(device_id)]
        chosen = self.camera(device_id)["photo_entity"]
        if chosen in options:
            return chosen
        return options[0] if options else None

    def all_phones(self) -> list[dict[str, Any]]:
        """List the phones and tablets that can receive a notification."""
        phones = []
        for entry in self.hass.config_entries.async_entries("mobile_app"):
            name = entry.data.get("device_name") or entry.title
            service = slugify(f"mobile_app_{name}")
            if not self.hass.services.has_service("notify", service):
                service = None
            phones.append(
                {
                    "id": entry.entry_id,
                    "name": entry.title or name,
                    "service": service,
                    "apple": entry.data.get("manufacturer") == "Apple",
                    "selected": entry.entry_id in self.phones,
                }
            )
        return sorted(phones, key=lambda phone: phone["name"].lower())

    # ---------- Pause ----------

    @property
    def paused(self) -> bool:
        """Tell whether the alerts are paused."""
        if self.paused_until in (None, FOREVER):
            return self.paused_until == FOREVER
        until = dt_util.parse_datetime(self.paused_until)
        return until is not None and until > dt_util.utcnow()

    @callback
    def pause(self, minutes: int | None) -> None:
        """Pause the alerts: 0 resumes, None pauses until resumed."""
        if minutes == 0:
            self.paused_until = None
        elif minutes is None:
            self.paused_until = FOREVER
        else:
            until = dt_util.utcnow() + timedelta(minutes=minutes)
            self.paused_until = until.isoformat()
        self._schedule_resume()
        self._changed()

    @callback
    def _schedule_resume(self) -> None:
        if self._unsub_pause:
            self._unsub_pause()
            self._unsub_pause = None
        if self.paused_until in (None, FOREVER):
            return
        if not self.paused:
            self.paused_until = None
            return

        @callback
        def resume(_now: datetime) -> None:
            self._unsub_pause = None
            self.paused_until = None
            self._changed()

        self._unsub_pause = async_track_point_in_utc_time(
            self.hass, resume, dt_util.parse_datetime(self.paused_until)
        )

    @callback
    def _phone_action(self, event: Event) -> None:
        """Handle the button of a notification."""
        if event.data.get("action") == ACTION_PAUSE:
            self.pause(60)

    # ---------- Settings ----------

    @callback
    def update_settings(self, changes: dict[str, Any]) -> None:
        """Change the alarm or the phones."""
        if "alarm" in changes and changes["alarm"] != self.alarm:
            self.alarm = changes["alarm"]
            self._last_mode = None
            self._track()
            self.routines.refresh()
            self.presence.alarm_chosen()
        if "phones" in changes:
            self.phones = changes["phones"]
        self._changed()

    @callback
    def update_camera(self, device_id: str, changes: dict[str, Any]) -> None:
        """Change a camera."""
        self.cameras[device_id] = {**self.cameras.get(device_id, {}), **changes}
        self._changed()

    @callback
    def update_rule(self, detection_id: str, changes: dict[str, Any]) -> None:
        """Change a detection."""
        entry = next(
            (e for e in self._detections.values() if e.id == detection_id), None
        )
        if entry is None:
            raise HomeAssistantError("Cette détection n'existe plus")
        self.rules[detection_id] = merge_rule(self.rule(entry), changes)
        self._changed()

    @callback
    def update_routine(self, block: str, changes: dict[str, Any]) -> None:
        """Change what the alarm does by itself."""
        self.routines.update(block, changes)
        self._changed()

    @callback
    def refresh_page(self) -> None:
        """Show the new state on the page."""
        async_dispatcher_send(self.hass, SIGNAL_UPDATE)

    async def log_alarm(
        self, message: str, level: str, title: str = "Alarme"
    ) -> None:
        """Write an alarm event in the journal, and notify unless the level is off."""
        item = {
            "id": uuid4().hex,
            "time": dt_util.now().isoformat(),
            "alarm": True,
            "camera": title,
            "message": message,
            "level": level,
            "mode": self.mode,
            "sent": 0,
            "errors": [],
        }
        self.history = [item, *self.history][:HISTORY_SIZE]
        if level != "off":
            item["sent"], item["errors"] = await self.notify(
                level,
                title,
                message,
                tag=f"{DOMAIN}_alarm_{item['id']}",
                alarm=True,
            )
        self._changed()

    @callback
    def copy_camera(self, device_id: str) -> None:
        """Give the detection settings of a camera to all the others."""
        source = {
            self.kind(entry): self.rule(entry)
            for entry in self._detections.values()
            if entry.device_id == device_id
        }
        for entry in self._detections.values():
            if entry.device_id != device_id and (rule := source.get(self.kind(entry))):
                self.rules[entry.id] = merge_rule(rule, {})
        self._changed()

    def snapshot(self) -> dict[str, Any]:
        """Return everything the page shows."""
        cameras: dict[str, dict[str, Any]] = {}
        for entry in self._detections.values():
            device_id = entry.device_id
            if device_id not in cameras:
                cameras[device_id] = {
                    **self.camera(device_id),
                    "id": device_id,
                    "name": self.camera_name(device_id),
                    "photo_entity": self.photo_entity(device_id),
                    "photo_options": [
                        {
                            "entity_id": e.entity_id,
                            "name": e.name or e.original_name or e.entity_id,
                        }
                        for e in self.photo_entities(device_id)
                    ],
                    "detections": [],
                }
            cameras[device_id]["detections"].append(
                {
                    "id": entry.id,
                    "entity_id": entry.entity_id,
                    "kind": self.kind(entry),
                    "name": entry.name or entry.original_name or self.kind(entry),
                    **self.rule(entry),
                }
            )
        state = self.hass.states.get(self.alarm) if self.alarm else None
        return {
            "cameras": sorted(cameras.values(), key=lambda c: c["name"].lower()),
            "alarm": self.alarm,
            "alarm_available": not self.alarm
            or (
                state is not None
                and state.state not in (STATE_UNAVAILABLE, STATE_UNKNOWN)
            ),
            "alarm_options": self.alarm_options(),
            "modes": self.modes,
            "mode": self.mode,
            "phones": self.all_phones(),
            "paused": self.paused,
            "routines": self.routines.snapshot(),
            "paused_until": self.paused_until if self.paused else None,
            "history": [
                {**item, "image": self.image_url(item["id"])} for item in self.history
            ],
        }

    # ---------- Alerts ----------

    @callback
    def _state_changed(self, event: Event) -> None:
        """React to a detection or to the alarm."""
        entity_id = event.data["entity_id"]
        if entity_id == self.alarm:
            self._remember_mode()
            async_dispatcher_send(self.hass, SIGNAL_UPDATE)
            return
        old, new = event.data["old_state"], event.data["new_state"]
        # No old state means that Home Assistant is starting.
        if new is None or old is None or new.state != STATE_ON or old.state == STATE_ON:
            return
        entry = self._detections.get(entity_id)
        if entry is None or self.paused:
            return
        camera = self.camera(entry.device_id)
        rule = self.rule(entry)
        if not camera["enabled"] or not in_schedule(rule["schedule"], dt_util.now()):
            return
        level = level_for(rule, self.mode, self.modes)
        if level == "off":
            return
        now, rank = dt_util.utcnow(), LEVELS.index(level)
        if last := self._last_sent.get(entry.id):
            recent = now - last[0] < timedelta(minutes=rule["cooldown"])
            # A stronger alert is never held back by a weaker one.
            if recent and rank <= last[1]:
                return
        self._last_sent[entry.id] = (now, rank)
        self.entry.async_create_task(self.hass, self._alert(entry, level))

    async def _alert(self, entry: er.RegistryEntry, level: str) -> None:
        """Take a picture and notify the phones."""
        alert_id = uuid4().hex
        now = dt_util.now()
        kind = self.kind(entry)
        name = self.camera_name(entry.device_id)
        message = MESSAGES.get(kind) or entry.name or entry.original_name or kind
        source = self.photo_entity(entry.device_id)
        await self._take_photo(entry.device_id, alert_id)
        item = {
            "id": alert_id,
            "time": now.isoformat(),
            "camera": name,
            "message": message,
            "level": level,
            "mode": self.mode,
            "sent": 0,
            "errors": [],
        }
        self.history = [item, *self.history][:HISTORY_SIZE]
        item["sent"], item["errors"] = await self.notify(
            level,
            name,
            f"{message} à {now:%H:%M}",
            tag=f"{DOMAIN}_{entry.id}",
            image=self.image_url(alert_id),
            source=source,
        )
        self._changed()

    async def _take_photo(self, device_id: str, alert_id: str) -> None:
        """Keep a picture of the camera, if it is wanted and possible."""
        source = self.photo_entity(device_id)
        if not source or not self.camera(device_id)["photo"]:
            return
        try:
            async with asyncio.timeout(IMAGE_TIMEOUT):
                image = await async_get_image(self.hass, source, IMAGE_TIMEOUT)
        except (HomeAssistantError, TimeoutError) as err:
            _LOGGER.warning("No picture from %s: %s", source, err or "timeout")
            return
        self.images[alert_id] = (image.content_type, image.content)
        while len(self.images) > IMAGES_SIZE:
            self.images.popitem(last=False)

    async def test_camera(self, device_id: str) -> dict[str, Any]:
        """Send a normal notification with a picture, whatever the settings say."""
        if all(e.device_id != device_id for e in self._detections.values()):
            raise HomeAssistantError("Cette caméra n'existe plus")
        alert_id = uuid4().hex
        await self._take_photo(device_id, alert_id)
        image = self.image_url(alert_id)
        sent, errors = await self.notify(
            "normal",
            self.camera_name(device_id),
            f"Essai à {dt_util.now():%H:%M}",
            tag=f"{DOMAIN}_test_{device_id}",
            image=image,
            source=self.photo_entity(device_id),
        )
        return {"sent": sent, "errors": errors, "photo": image is not None}

    @callback
    def image_url(self, alert_id: str) -> str | None:
        """Return a private link to a picture, valid for a day."""
        if alert_id not in self.images:
            return None
        return async_sign_path(
            self.hass,
            f"/api/{DOMAIN}/image/{alert_id}.jpg",
            timedelta(days=1),
            use_content_user=True,
        )

    async def notify(
        self,
        level: str,
        title: str,
        message: str,
        *,
        tag: str,
        image: str | None = None,
        source: str | None = None,
        alarm: bool = False,
    ) -> tuple[int, list[str]]:
        """Send to the chosen phones; return how many got it and the failures."""
        phones = [phone for phone in self.all_phones() if phone["selected"]]
        if level == "critical":
            title = f"🚨 {title}"

        async def send(phone: dict[str, Any]) -> None:
            if phone["service"] is None:
                raise HomeAssistantError("notifications désactivées sur ce téléphone")
            await self.hass.services.async_call(
                "notify",
                phone["service"],
                {
                    "title": title,
                    "message": message,
                    "data": payload(level, phone["apple"], tag, image, source, alarm),
                },
                blocking=True,
            )

        results = await asyncio.gather(
            *(send(phone) for phone in phones), return_exceptions=True
        )
        errors = []
        for phone, result in zip(phones, results, strict=True):
            if isinstance(result, Exception):
                _LOGGER.error("Alert not sent to %s: %s", phone["name"], result)
                errors.append(f"{phone['name']} : {result}")
        return len(phones) - len(errors), errors


def payload(
    level: str,
    apple: bool,
    tag: str,
    image: str | None,
    source: str | None,
    alarm: bool = False,
) -> dict[str, Any]:
    """Return the options of the notification for iPhone or Android."""
    url = f"/?more-info-entity-id={source}" if source else f"/{PANEL_PATH}"
    data: dict[str, Any] = {
        "tag": tag,
        "group": DOMAIN,
        "actions": [{"action": "URI", "title": "Réglages", "uri": f"/{PANEL_PATH}"}],
    }
    if level != "critical" and not alarm:
        # Not on a critical alert, where a tap by mistake would silence an intrusion.
        data["actions"].insert(0, {"action": ACTION_PAUSE, "title": "Pause 1 h"})
    if image:
        data["image"] = image
    if apple:
        data["url"] = url
        if image:
            data["attachment"] = {"content-type": "jpeg"}
        if level == "critical":
            data["push"] = {"sound": {"name": "default", "critical": 1, "volume": 1.0}}
        elif level == "silent":
            data["push"] = {"interruption-level": "passive"}
        return data
    data["clickAction"] = url
    channel = "Alarme" if alarm else "Caméras"
    if level == "critical":
        # Rings like an alarm clock, even when the phone is on silent.
        data.update(ttl=0, priority="high", channel="alarm_stream")
    elif level == "silent":
        data.update(channel=f"{channel} (discrètes)", importance="low")
    else:
        data.update(ttl=0, priority="high", channel=channel, importance="high")
    return data
