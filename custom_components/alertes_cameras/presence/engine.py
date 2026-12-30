"""Run the simulation: decide when it is active and move the devices."""

from __future__ import annotations

import asyncio
import logging
import socket
from copy import deepcopy
from datetime import date, datetime, timedelta
from typing import TYPE_CHECKING, Any
from uuid import uuid4

from homeassistant.config_entries import (
    SIGNAL_CONFIG_ENTRY_CHANGED,
    ConfigEntry,
    ConfigEntryChange,
    ConfigEntryDisabler,
    ConfigEntryState,
)
from homeassistant.const import EntityCategory
from homeassistant.core import CALLBACK_TYPE, Event, HomeAssistant, State, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.dispatcher import (
    async_dispatcher_connect,
    async_dispatcher_send,
)
from homeassistant.helpers.event import (
    async_track_state_change_event,
    async_track_time_change,
)
from homeassistant.helpers.start import async_at_started
from homeassistant.helpers.storage import Store
from homeassistant.helpers.sun import get_astral_event_date
from homeassistant.util import dt as dt_util

from .const import (
    ARMED_MODES,
    AUTO,
    DEFAULT_USE,
    DOMAIN,
    FORBIDDEN_COVERS,
    LAMP_DOMAINS,
    OLD_DOMAIN,
    ON,
    SIGNAL_UPDATE,
    STORE_KEY,
    TV_DOMAIN,
    default_settings,
)
from .planner import at, cover_plan, cover_state, day_plan, merge, season

if TYPE_CHECKING:
    from ..engine import AlertEngine

_LOGGER = logging.getLogger(__name__)

HISTORY_SIZE = 60
SERVICE_TIMEOUT = 25
TRIES = 3
RETRY_DELAY = 50
TEST_WAIT = {"lamp": 10, "tv": 45}
TEST_HOLD = 5

FEATURE_POSITION = 4  # CoverEntityFeature.SET_POSITION
FEATURE_TURN_ON = 128  # MediaPlayerEntityFeature.TURN_ON
FEATURE_TURN_OFF = 256  # MediaPlayerEntityFeature.TURN_OFF


def send_magic_packet(mac: str) -> None:
    """Wake a device up on the local network."""
    data = b"\xff" * 6 + bytes.fromhex(mac.replace(":", "").replace("-", "")) * 16
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        sock.sendto(data, ("255.255.255.255", 9))


def kind_of(entity_id: str) -> str:
    """Tell a TV from a lamp."""
    return "tv" if entity_id.startswith(f"{TV_DOMAIN}.") else "lamp"


def reachable(state: State | None) -> bool:
    """Tell whether a device can receive orders."""
    return state is not None and state.state != "unavailable"


def is_on(state: State | None) -> bool:
    """Tell whether a lamp or a TV is on."""
    if state is None:
        return False
    if state.domain == TV_DOMAIN:
        return state.state not in ("off", "standby", "unavailable", "unknown")
    return state.state == "on"


class PresenceEngine:
    """All the settings and the logic of the simulation."""

    def __init__(self, main: AlertEngine) -> None:
        """Prepare the engine."""
        # The alarm is the one of the whole application.
        self.main = main
        self.hass: HomeAssistant = main.hass
        self.entry: ConfigEntry = main.entry
        self._store: Store[dict[str, Any]] = Store(self.hass, 1, STORE_KEY)
        self.settings = default_settings()
        self.seed = uuid4().hex
        self.active = False
        self.history: list[dict[str, Any]] = []
        # Lamps and TVs that the simulation is dealing with.
        self._handled: dict[str, dict[str, Any]] = {}
        # Last position asked to each cover, only while active.
        self._covers: dict[str, str] = {}
        self._alarm_mode: str | None = None
        self._away_since: str | None = None
        self._testing: set[str] = set()
        self._lock = asyncio.Lock()
        self._unsub_alarm: CALLBACK_TYPE | None = None
        self._started = False

    # ---------- Life cycle ----------

    async def async_load(self) -> None:
        """Read the saved settings."""
        if data := await self._store.async_load():
            self._read(data)

    @callback
    def _read(self, data: dict[str, Any]) -> None:
        """Use saved settings, from here or from the old integration."""
        known = default_settings()
        self.settings = {
            **known,
            **{key: value for key, value in data["settings"].items() if key in known},
        }
        self.seed = data["seed"]
        self.active = data["active"]
        self.history = data["history"]
        self._handled = data["handled"]
        self._covers = data["covers"]
        self._alarm_mode = data["alarm_mode"]
        self._away_since = data["away_since"]

    @callback
    def async_start(self) -> None:
        """Wait until the house is ready, then check every minute."""
        self.entry.async_on_unload(async_at_started(self.hass, self._ready))

    async def _ready(self, _hass: HomeAssistant) -> None:
        self._started = True
        self._track_alarm()
        self.entry.async_on_unload(
            async_track_time_change(self.hass, self._minute, second=0)
        )
        self.entry.async_on_unload(
            async_dispatcher_connect(
                self.hass, SIGNAL_CONFIG_ENTRY_CHANGED, self._entry_changed
            )
        )
        await self.async_tick()

    async def _minute(self, _now: datetime) -> None:
        await self.async_tick()

    async def async_stop(self) -> None:
        """Stop and save."""
        self._started = False
        if self._unsub_alarm:
            self._unsub_alarm()
            self._unsub_alarm = None
        await self._store.async_save(self._data())

    def _data(self) -> dict[str, Any]:
        return {
            "settings": self.settings,
            "seed": self.seed,
            "active": self.active,
            "history": self.history,
            "handled": self._handled,
            "covers": self._covers,
            "alarm_mode": self._alarm_mode,
            "away_since": self._away_since,
        }

    @callback
    def _changed(self) -> None:
        """Save soon and refresh the screens."""
        self._store.async_delay_save(self._data, 1)
        async_dispatcher_send(self.hass, SIGNAL_UPDATE)

    @callback
    def tick_soon(self) -> None:
        """Check now instead of at the next minute."""
        if self._started:
            self.entry.async_create_task(self.hass, self.async_tick(), "tick")

    # ---------- When to run ----------

    # The old integration may still be there: never act at the same time.

    def _old_entry(self) -> ConfigEntry | None:
        entries = self.hass.config_entries.async_entries(OLD_DOMAIN)
        return entries[0] if entries else None

    def _old_runs(self) -> bool:
        """Tell whether the old integration can still move the devices."""
        entry = self._old_entry()
        return entry is not None and (
            entry.disabled_by is None
            or entry.state is not ConfigEntryState.NOT_LOADED
        )

    def _untouched(self) -> bool:
        """Tell whether nothing was chosen here yet."""
        return not self.settings["devices"] and not self.settings["covers"]

    @callback
    def _entry_changed(self, _change: ConfigEntryChange, entry: ConfigEntry) -> None:
        if entry.domain == OLD_DOMAIN:
            self.tick_soon()
            async_dispatcher_send(self.hass, SIGNAL_UPDATE)

    async def async_take_over(self) -> None:
        """Stop the old integration, then continue with its settings."""
        if (entry := self._old_entry()) is None:
            raise HomeAssistantError("L'ancienne appli n'est plus installée")
        if entry.disabled_by is None:
            # Stopping it also makes it save its settings.
            await self.hass.config_entries.async_set_disabled_by(
                entry.entry_id, ConfigEntryDisabler.USER
            )
        if self._old_runs():
            raise HomeAssistantError(
                "L'ancienne appli ne s'arrête pas. Redémarre Home Assistant"
            )
        if self._untouched():
            data = await Store(self.hass, 1, OLD_DOMAIN).async_load()
            async with self._lock:
                if data:
                    # First the alarm: choosing one forgets how long it is armed.
                    if not self.main.alarm and (alarm := data["settings"].get("alarm")):
                        self.main.update_settings({"alarm": alarm})
                    self._read(data)
        self._changed()
        await self.async_tick()

    def controls(self, cover: str) -> bool:
        """Tell whether the simulation wants this cover open right now."""
        return self.active and self._covers.get(cover) in ("open", "shade")

    def lit(self, entity_id: str) -> bool:
        """Tell whether the simulation turned this device on."""
        return self.active and bool(self._handled.get(entity_id, {}).get("mine"))

    @callback
    def adopt(self, entity_id: str) -> bool:
        """Keep a light that is on, if it belongs to the plan of this moment."""
        item = self._handled.get(entity_id)
        if not self.active or item is None or item["off_tries"]:
            return False
        item.update(mine=True, seen=True)
        return True

    @callback
    def let_go(self, entities: list[str]) -> None:
        """Never turn these devices off: somebody is using them now."""
        for entity_id in entities:
            if item := self._handled.get(entity_id):
                item.update(mine=False, seen=True)

    def alarm_modes(self) -> list[str]:
        """List the modes that the chosen alarm has."""
        state = self.hass.states.get(self.main.alarm or "")
        features = (state and state.attributes.get("supported_features")) or 0
        modes = [mode for mode, bit in ARMED_MODES.items() if int(features) & bit]
        return modes or ["armed_home", "armed_away", "armed_night"]

    @callback
    def alarm_chosen(self) -> None:
        """Follow another alarm."""
        self._alarm_mode = self._away_since = None
        self._track_alarm()
        self._changed()
        self.tick_soon()

    @callback
    def _track_alarm(self) -> None:
        if self._unsub_alarm:
            self._unsub_alarm()
            self._unsub_alarm = None
        if alarm := self.main.alarm:
            self._unsub_alarm = async_track_state_change_event(
                self.hass, [alarm], self._alarm_changed
            )

    @callback
    def _alarm_changed(self, _event: Event) -> None:
        self.tick_soon()

    @callback
    def _read_alarm(self, now: datetime) -> None:
        """Follow the alarm, and keep its last mode when it does not answer."""
        state = self.hass.states.get(self.main.alarm or "")
        if not self.main.alarm:
            self._alarm_mode = None
        elif state and state.state in ("disarmed", "arming", *ARMED_MODES):
            self._alarm_mode = state.state
        elif state and state.attributes.get("arm_mode") in ARMED_MODES:
            self._alarm_mode = state.attributes["arm_mode"]
        if self._alarm_mode in self.settings["alarm_modes"]:
            self._away_since = self._away_since or now.isoformat()
        else:
            self._away_since = None

    def _starts_at(self) -> datetime | None:
        """Return when the automatic mode starts, if the house is empty."""
        if self._away_since is None:
            return None
        since = dt_util.parse_datetime(self._away_since)
        return since + timedelta(minutes=self.settings["delay"])

    def _should_run(self, now: datetime) -> bool:
        if self._old_runs():
            return False
        if self.settings["mode"] != AUTO:
            return self.settings["mode"] == ON
        start = self._starts_at()
        return start is not None and start <= now

    # ---------- Plan ----------

    def _sun(self, day: date) -> tuple[datetime, datetime]:
        zone = dt_util.get_default_time_zone()
        return (
            get_astral_event_date(self.hass, "sunrise", day) or at(day, "07:00", zone),
            get_astral_event_date(self.hass, "sunset", day) or at(day, "19:00", zone),
        )

    def _day_plan(self, day: date) -> dict[str, list[tuple[datetime, datetime]]]:
        zone = dt_util.get_default_time_zone()
        return day_plan(self.settings, day, self._sun, zone, self.seed)

    def _cover_plan(self, entity_id: str, day: date) -> dict[str, Any]:
        zone = dt_util.get_default_time_zone()
        return cover_plan(self.settings, entity_id, day, self._sun, zone, self.seed)

    def temperature(self) -> float | None:
        """Return the temperature outside."""
        state = self.hass.states.get(self.settings["temp_entity"] or "")
        try:
            value = float(state.state) if state else None
        except ValueError:
            return None
        return value if value is not None and -60 < value < 70 else None

    # ---------- Every minute ----------

    async def async_tick(self) -> None:
        """Bring the house to what the plan says."""
        async with self._lock:
            # During an alert, sirens, lights and covers belong to the alert.
            if not self._started or self.main.routines.in_alert:
                return
            now = dt_util.utcnow()
            before = (self._alarm_mode, self._away_since)
            self._read_alarm(now)
            run = self._should_run(now)
            changed = before != (self._alarm_mode, self._away_since)
            if run != self.active:
                self.active = run
                self._log(None, "start" if run else "stop")
                changed = True
                if not run:
                    self._covers = {}
                    if not self.settings["stop_off"]:
                        self._handled = {}
            today = dt_util.now().date()
            wanted: dict[str, str] = {}
            if run:
                # The evening of the day before can end after midnight.
                plans = [self._day_plan(today - timedelta(days=1)), self._day_plan(today)]
                for entity_id in self.settings["devices"]:
                    parts = merge([p for plan in plans for p in plan.get(entity_id, [])])
                    for start, end in parts:
                        if start <= now < end:
                            wanted[entity_id] = start.isoformat()
            jobs = [
                self._device(entity_id, wanted.get(entity_id), now)
                for entity_id in {*self.settings["devices"], *self._handled}
                if entity_id not in self._testing
            ]
            if run:
                self._covers = {
                    e: s for e, s in self._covers.items() if e in self.settings["covers"]
                }
                jobs += [self._cover(e, today, now) for e in self.settings["covers"]]
            if any(await asyncio.gather(*jobs)) or changed:
                self._changed()

    @staticmethod
    def _due(item: dict[str, Any], now: datetime) -> bool:
        """Leave a device most of a minute to answer before trying again."""
        if now.timestamp() - item["at"] < RETRY_DELAY:
            return False
        item["at"] = now.timestamp()
        return True

    async def _device(self, entity_id: str, key: str | None, now: datetime) -> bool:
        """Switch a lamp or a TV. Return whether something changed."""
        state = self.hass.states.get(entity_id)
        item = self._handled.get(entity_id)
        if key is None:
            return await self._release(entity_id, state, item, now)
        if not reachable(state):
            return False
        if item is None or item["key"] != key or item["off_tries"]:
            # Never take over a device that somebody else turned on.
            mine = not is_on(state) or bool(item and item["mine"])
            self._handled[entity_id] = item = {
                "key": key,
                "mine": mine,
                "seen": is_on(state),
                "tries": 0,
                "off_tries": 0,
                "wait": 0,
                "at": now.timestamp(),
            }
            if not item["seen"]:
                item["tries"] = 1
                if await self._switch(entity_id, True):
                    self._log(entity_id, "on")
            return True
        if item["seen"]:
            if item["mine"] and not is_on(state):
                # Turned off by hand: leave it alone until the next period.
                item["mine"] = False
                return True
            return False
        if is_on(state):
            item["seen"] = True
        elif not self._due(item, now):
            return False
        elif item["tries"] < TRIES:
            item["tries"] += 1
            await self._switch(entity_id, True, quiet=True)
        elif item["tries"] == TRIES:
            item["tries"] += 1
            self._log(entity_id, "no_answer")
        else:
            return False
        return True

    async def _release(
        self,
        entity_id: str,
        state: State | None,
        item: dict[str, Any] | None,
        now: datetime,
    ) -> bool:
        """Turn off what the simulation turned on, and nothing else."""
        if item is None:
            return False
        if state is None or not item["mine"]:
            del self._handled[entity_id]
        elif not reachable(state):
            return False
        elif not is_on(state):
            # A TV that is still starting shows as off for a moment.
            if item["seen"]:
                del self._handled[entity_id]
            elif not self._due(item, now):
                return False
            else:
                item["wait"] += 1
                if item["wait"] > TRIES:
                    del self._handled[entity_id]
        elif item["off_tries"] and not self._due(item, now):
            return False
        elif item["off_tries"] >= TRIES:
            self._log(entity_id, "still_on")
            del self._handled[entity_id]
        else:
            item["seen"] = True
            item["at"] = now.timestamp()
            item["off_tries"] += 1
            if await self._switch(entity_id, False) and item["off_tries"] == 1:
                self._log(entity_id, "off")
        return True

    async def _cover(self, entity_id: str, today: date, now: datetime) -> bool:
        """Move a cover when its wanted position changes."""
        previous = self._covers.get(entity_id)
        plan = self._cover_plan(entity_id, today)
        wanted = cover_state(self.settings, plan, now, previous, self.temperature())
        if wanted == previous:
            return False
        if previous is None:
            # The simulation just started: leave the cover as people left it.
            self._covers[entity_id] = wanted
            return True
        state = self.hass.states.get(entity_id)
        if not reachable(state):
            return False
        if {wanted, previous} == {"cold", "closed"}:
            if wanted == "cold":
                self._log(entity_id, "cold")
            self._covers[entity_id] = wanted
            return True
        features = int(state.attributes.get("supported_features") or 0)
        opening = self.settings["covers"][entity_id]["open"]
        position = {
            "closed": 0,
            "cold": 0,
            "open": opening,
            "shade": min(opening, self._shade_position(plan["season"])),
        }[wanted]
        self._covers[entity_id] = wanted
        if 0 < position < 100 and not features & FEATURE_POSITION:
            if wanted == "shade":
                self._log(entity_id, "no_position")
                return True
            position = 100
        data: dict[str, Any] = {}
        service = {0: "close_cover", 100: "open_cover"}.get(position)
        if service is None:
            service, data = "set_cover_position", {"position": position}
        if await self._call("cover", service, entity_id, **data):
            self._log(entity_id, wanted, position)
        return True

    def _shade_position(self, name: str) -> int:
        return self.settings[name].get("shade", {}).get("position", 100)

    # ---------- Orders ----------

    async def _call(
        self, domain: str, service: str, entity_id: str, quiet: bool = False, **data: Any
    ) -> bool:
        """Call a service, and write the failures in the history."""
        try:
            async with asyncio.timeout(SERVICE_TIMEOUT):
                await self.hass.services.async_call(
                    domain, service, {"entity_id": entity_id, **data}, blocking=True
                )
        except Exception as err:  # noqa: BLE001
            # A device that fails must not stop the others.
            _LOGGER.warning("%s.%s on %s: %s", domain, service, entity_id, err)
            if not quiet:
                self._log(entity_id, "error", str(err) or type(err).__name__)
            return False
        return True

    def mac(self, entity_id: str) -> str | None:
        """Return the network address of a TV."""
        entry = er.async_get(self.hass).async_get(entity_id)
        if entry is None or entry.device_id is None:
            return None
        device = dr.async_get(self.hass).async_get(entry.device_id)
        for name, value in device.connections if device else ():
            if name == dr.CONNECTION_NETWORK_MAC:
                return value
        return None

    def wakes_by_network(self, entity_id: str) -> bool:
        """Tell whether a TV has no "turn on" of its own, like most Samsung TVs."""
        state = self.hass.states.get(entity_id)
        features = int((state and state.attributes.get("supported_features")) or 0)
        return kind_of(entity_id) == "tv" and not features & FEATURE_TURN_ON

    async def _switch(self, entity_id: str, on: bool, quiet: bool = False) -> bool:
        if on and self.wakes_by_network(entity_id):
            if (mac := self.mac(entity_id)) is None:
                if not quiet:
                    self._log(entity_id, "no_wake")
                return False
            try:
                await self.hass.async_add_executor_job(send_magic_packet, mac)
            except (OSError, ValueError) as err:
                if not quiet:
                    self._log(entity_id, "error", str(err))
                return False
            return True
        domain = entity_id.split(".")[0]
        return await self._call(
            domain, "turn_on" if on else "turn_off", entity_id, quiet=quiet
        )

    async def async_test(self, entity_id: str) -> bool:
        """Turn a device on for a few seconds. Return whether it answered."""
        state = self.hass.states.get(entity_id)
        if entity_id not in self.settings["devices"] or not reachable(state):
            raise HomeAssistantError("Cet appareil ne répond pas")
        if entity_id in self._testing or entity_id in self._handled:
            raise HomeAssistantError("La simulation utilise déjà cet appareil")
        if is_on(state):
            raise HomeAssistantError("Il est déjà allumé. Éteins-le, puis réessaie")
        if self.wakes_by_network(entity_id) and not self.mac(entity_id):
            raise HomeAssistantError("Home Assistant ne sait pas allumer cette télé")
        self._testing.add(entity_id)
        try:
            await self._switch(entity_id, True)
            for _ in range(TEST_WAIT[kind_of(entity_id)]):
                if is_on(self.hass.states.get(entity_id)):
                    break
                await asyncio.sleep(1)
            else:
                return False
            await asyncio.sleep(TEST_HOLD)
            await self._switch(entity_id, False)
            return True
        finally:
            self._testing.discard(entity_id)

    # ---------- Settings ----------

    @callback
    def update_settings(self, changes: dict[str, Any]) -> None:
        """Change some settings."""
        old = self.settings
        new = {**old, **deepcopy(changes)}
        for entity_id in new["covers"]:
            state = self.hass.states.get(entity_id)
            if state and state.attributes.get("device_class") in FORBIDDEN_COVERS:
                raise HomeAssistantError("La simulation n'ouvre ni garage ni portail")
        if "devices" in changes:
            new["slots"] = deepcopy(new["slots"])
            for slot in new["slots"]:
                slot["devices"] = {
                    e: u for e, u in slot["devices"].items() if e in new["devices"]
                }
                for entity_id in new["devices"]:
                    use = DEFAULT_USE[kind_of(entity_id)].get(slot["id"])
                    if entity_id not in old["devices"] and use:
                        slot["devices"].setdefault(entity_id, use)
        self.settings = new
        self._changed()
        self.tick_soon()

    # ---------- What the page shows ----------

    @callback
    def _log(self, entity_id: str | None, action: str, detail: Any = None) -> None:
        self.history.insert(
            0,
            {
                "time": dt_util.utcnow().isoformat(),
                "name": self.name(entity_id) if entity_id else None,
                "action": action,
                "detail": detail,
            },
        )
        del self.history[HISTORY_SIZE:]

    def name(self, entity_id: str) -> str:
        """Return the name of a device."""
        state = self.hass.states.get(entity_id)
        return state.name if state else entity_id

    def _area(self, entity_id: str) -> str | None:
        entry = er.async_get(self.hass).async_get(entity_id)
        if entry is None:
            return None
        area_id = entry.area_id
        if area_id is None and entry.device_id:
            device = dr.async_get(self.hass).async_get(entry.device_id)
            area_id = device.area_id if device else None
        area = ar.async_get(self.hass).async_get_area(area_id) if area_id else None
        return area.name if area else None

    def _options(self, *domains: str) -> list[dict[str, Any]]:
        """List the entities that can be chosen."""
        registry = er.async_get(self.hass)
        result = []
        for state in self.hass.states.async_all(domains):
            entry = registry.async_get(state.entity_id)
            if entry and (entry.hidden_by or entry.platform == DOMAIN):
                continue
            if entry and entry.entity_category in (
                EntityCategory.CONFIG,
                EntityCategory.DIAGNOSTIC,
            ):
                continue
            result.append(
                {
                    "entity_id": state.entity_id,
                    "name": state.name,
                    "area": self._area(state.entity_id),
                }
            )
        return sorted(result, key=lambda o: ((o["area"] or "~").lower(), o["name"].lower()))

    def _minutes(self, day: date, interval: tuple[datetime, datetime]) -> dict[str, Any]:
        """Describe an interval for the drawing of the day."""
        local = [dt_util.as_local(moment) for moment in interval]
        return {
            "from": local[0].strftime("%H:%M"),
            "to": local[1].strftime("%H:%M"),
            "x": [
                (moment.date() - day).days * 1440 + moment.hour * 60 + moment.minute
                for moment in local
            ],
        }

    def _show_day(self, day: date) -> dict[str, Any]:
        plan = self._day_plan(day)
        covers = {}
        for entity_id in self.settings["covers"]:
            item = self._cover_plan(entity_id, day)
            covers[entity_id] = {
                key: self._minutes(day, item[key]) if item[key] else None
                for key in ("open", "shade")
            }
        return {
            "date": day.isoformat(),
            "season": season(self.settings, day),
            "sun": self._minutes(day, self._sun(day)),
            "devices": {
                entity_id: [self._minutes(day, part) for part in plan.get(entity_id, [])]
                for entity_id in self.settings["devices"]
            },
            "covers": covers,
        }

    def _info(self, entity_id: str) -> dict[str, Any]:
        state = self.hass.states.get(entity_id)
        features = int((state and state.attributes.get("supported_features")) or 0)
        info = {
            "name": self.name(entity_id),
            "area": self._area(entity_id),
            "available": reachable(state),
            "kind": "cover" if entity_id.startswith("cover.") else kind_of(entity_id),
        }
        if info["kind"] == "cover":
            info["position"] = bool(features & FEATURE_POSITION)
        elif info["kind"] == "tv":
            info["wake"] = (
                "service"
                if not self.wakes_by_network(entity_id)
                else "network" if self.mac(entity_id) else "none"
            )
            info["can_stop"] = bool(features & FEATURE_TURN_OFF)
        return info

    def snapshot(self) -> dict[str, Any]:
        """Return everything the page shows."""
        today = dt_util.now().date()
        start = self._starts_at()
        old = self._old_entry()
        return {
            # What to say about the old integration, if it is still there.
            "old": old
            and {"runs": self._old_runs(), "import": self._untouched()},
            "alarm": self.main.alarm,
            "settings": self.settings,
            "active": self.active,
            "starts_at": start.isoformat()
            if start and not self.active and self.settings["mode"] == AUTO
            else None,
            "alarm_mode": self._alarm_mode,
            "alarm_modes": self.alarm_modes(),
            "alarm_available": reachable(
                self.hass.states.get(self.main.alarm or "")
            ),
            "temperature": self.temperature(),
            "info": {
                entity_id: self._info(entity_id)
                for entity_id in [*self.settings["devices"], *self.settings["covers"]]
            },
            "days": [self._show_day(today), self._show_day(today + timedelta(days=1))],
            "options": {
                "lamps": self._options(*LAMP_DOMAINS),
                "tvs": self._options(TV_DOMAIN),
                "covers": [
                    option
                    for option in self._options("cover")
                    if self.hass.states.get(option["entity_id"]).attributes.get(
                        "device_class"
                    )
                    not in FORBIDDEN_COVERS
                ],
                "temps": [
                    option
                    for option in self._options("sensor")
                    if self.hass.states.get(option["entity_id"]).attributes.get(
                        "device_class"
                    )
                    == "temperature"
                ],
            },
            "history": self.history,
        }


