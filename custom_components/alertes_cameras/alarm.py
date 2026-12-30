"""Arm, disarm and react to the alarm without anyone touching it."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from copy import deepcopy
from datetime import datetime, timedelta
import logging
from typing import TYPE_CHECKING, Any
from uuid import uuid4

from homeassistant.components.automation import (
    automations_with_device,
    automations_with_entity,
)
from homeassistant.const import (
    STATE_HOME,
    STATE_OFF,
    STATE_ON,
    STATE_UNAVAILABLE,
    STATE_UNKNOWN,
)
from homeassistant.core import CALLBACK_TYPE, Event, HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.event import (
    async_call_later,
    async_track_state_change_event,
    async_track_time_change,
    async_track_time_interval,
)
from homeassistant.util import dt as dt_util

from .const import ARMED_MODES, DISARMED
from .presence.engine import is_on
from .rules import in_schedule

if TYPE_CHECKING:
    from .engine import AlertEngine

_LOGGER = logging.getLogger(__name__)

EVERY_DAY = [0, 1, 2, 3, 4, 5, 6]
MODE_NAMES = {
    "armed_home": "Présent",
    "armed_away": "Absent",
    "armed_night": "Nuit",
    "armed_vacation": "Vacances",
    "armed_custom_bypass": "Personnalisée",
}
GONE_MODES = ("armed_away", "armed_vacation")
INVALID = (None, STATE_UNAVAILABLE, STATE_UNKNOWN)

# Everything is off until it is chosen on the page.
DEFAULTS: dict[str, dict[str, Any]] = {
    "common": {"people": [], "code": None},
    "departure": {"enabled": False, "delay": 2, "turn_off": [], "notify": "silent"},
    "arrival": {
        "enabled": False,
        "notify": "silent",
        # Each cover has its own position, from 0 (closed) to 100 (open).
        "covers": {},
        # always, day (while the sun is up) or hours.
        "covers_when": "day",
        "start": "08:00",
        "end": "21:00",
        # Only when the sun is down.
        "turn_on": [],
    },
    "night": {
        "enabled": False,
        "time": "23:00",
        "days": EVERY_DAY,
        "mode": "armed_home",
        "sensors": [],
        "wait": False,
        "covers": [],
        "covers_away": False,
        "notify": "off",
    },
    "morning": {
        "enabled": False,
        "start": "06:00",
        "end": "08:00",
        "days": EVERY_DAY,
        "sensors": [],
        "covers": [],
        "position": 100,
        "turn_on": [],
        "player": None,
        "media": None,
        "delay": 15,
        "notify": "off",
    },
    "siren": {
        "enabled": False,
        "turn_on": [],
        "blink": [],
        "buttons": [],
        "presses": 2,
        "turn_off": False,
        "photos": True,
        "notify": "critical",
    },
    "smoke": {
        "enabled": False,
        "sensors": [],
        "turn_on": [],
        "blink": [],
        "buttons": [],
        "presses": 2,
        "covers": [],
        "turn_off": False,
        "notify": "critical",
    },
    # Detectors and cameras that stop working; the devices are found alone.
    "watch": {
        "enabled": True,
        "battery": 20,
        "delay": 30,
        "ignored": [],
        "notify": "normal",
    },
}
CHECK_AFTER = 10
WAIT_HOURS = 3
QUIET = timedelta(minutes=5)
# A shorter absence is probably a location error.
REAL_ABSENCE = timedelta(minutes=5)
PRESS_INTERVAL = 5
TEST_SECONDS = 10


class AlarmRoutines:
    """The departure, arrival, night, morning, siren and smoke blocks."""

    def __init__(self, engine: AlertEngine) -> None:
        """Start with everything off."""
        self.engine = engine
        self.hass: HomeAssistant = engine.hass
        self.config: dict[str, dict[str, Any]] = deepcopy(DEFAULTS)
        self._home: dict[str, bool] = {}
        self._empty_since: datetime | None = None
        self._unsubs: list[CALLBACK_TYPE] = []
        self._leave: CALLBACK_TYPE | None = None
        self._waiting: CALLBACK_TYPE | None = None
        self._checks: set[CALLBACK_TYPE] = set()
        self._arming_until: datetime | None = None
        self._morning_done: str | None = None
        self._signals: dict[str, asyncio.Task[None]] = {}
        self._smoky: set[str] = set()
        # The alert that the buttons of the notifications can end.
        self._alert_ids: dict[str, str] = {}

    # ---------- Settings ----------

    @callback
    def load(self, saved: dict[str, dict[str, Any]]) -> None:
        """Read the saved settings; what is missing keeps its default."""
        for block, values in saved.items():
            if block in self.config:
                self.config[block].update(values)

    @callback
    def update(self, block: str, changes: dict[str, Any]) -> None:
        """Change a block."""
        self.config[block].update(changes)
        self.refresh()

    def snapshot(self) -> dict[str, Any]:
        """Return the settings, without the secret code."""
        common = self.config["common"]
        return {
            **self.config,
            "common": {"people": common["people"], "has_code": bool(common["code"])},
            "ringing": self.ringing,
            "automations": self._other_automations(),
        }

    def _other_automations(self) -> list[dict[str, str]]:
        """List the automations of the house that also use the alarm."""
        if not self.engine.alarm:
            return []
        found = set(automations_with_entity(self.hass, self.engine.alarm))
        entry = er.async_get(self.hass).async_get(self.engine.alarm)
        if entry and entry.device_id:
            found.update(automations_with_device(self.hass, entry.device_id))
        states = [self.hass.states.get(entity_id) for entity_id in found]
        return sorted(
            ({"entity_id": s.entity_id, "name": s.name.strip()} for s in states if s),
            key=lambda item: item["name"].lower(),
        )

    # ---------- Life cycle ----------

    @callback
    def refresh(self) -> None:
        """Listen to what the enabled blocks need."""
        self._unsubscribe()
        track = self._unsubs.append
        smoke = self.config["smoke"]
        if smoke["enabled"] and smoke["sensors"]:
            track(
                async_track_state_change_event(
                    self.hass, smoke["sensors"], self._check_smoke
                )
            )
            self._check_smoke()
        else:
            self._smoky.clear()
            self.stop_signal("smoke")
        if not self.engine.alarm:
            self._cancel_leave()
            self._stop_waiting()
            self.stop_signal("siren")
            return
        people = self.config["common"]["people"]
        for person in people:
            self._read_person(person)
        if people:
            track(async_track_state_change_event(self.hass, people, self._person_moved))
        track(
            async_track_state_change_event(
                self.hass, [self.engine.alarm], self._alarm_changed
            )
        )
        track(self.hass.bus.async_listen("alarmo_failed_to_arm", self._alarmo_failed))
        night, morning = self.config["night"], self.config["morning"]
        if night["enabled"]:
            hour, minute = map(int, night["time"].split(":"))
            track(
                async_track_time_change(
                    self.hass, self._night, hour=hour, minute=minute, second=0
                )
            )
        else:
            self._stop_waiting()
        if morning["enabled"] and morning["sensors"]:
            track(
                async_track_state_change_event(
                    self.hass, morning["sensors"], self._morning_motion
                )
            )
        if not self.config["departure"]["enabled"]:
            self._cancel_leave()
        if not self.config["siren"]["enabled"]:
            self.stop_signal("siren")

    @callback
    def _unsubscribe(self) -> None:
        while self._unsubs:
            self._unsubs.pop()()

    @callback
    def stop(self) -> None:
        """Stop everything."""
        self._unsubscribe()
        self._cancel_leave()
        self._stop_waiting()
        for block in self.ringing:
            self.stop_signal(block)
        while self._checks:
            self._checks.pop()()

    def _run(self, coroutine: Any) -> asyncio.Task[Any]:
        return self.engine.entry.async_create_background_task(
            self.hass, coroutine, "alertes_cameras alarm"
        )

    @callback
    def _later(self, seconds: float, action: Callable[[], None]) -> None:
        """Run once later, unless the integration stops before."""

        @callback
        def fire(_now: datetime) -> None:
            self._checks.discard(cancel)
            action()

        cancel = async_call_later(self.hass, seconds, fire)
        self._checks.add(cancel)

    # ---------- Tools ----------

    @property
    def state(self) -> str | None:
        """Return the state of the alarm."""
        state = self.hass.states.get(self.engine.alarm) if self.engine.alarm else None
        return state.state if state else None

    async def _call(
        self, domain: str, service: str, entities: str | list[str], **data: Any
    ) -> bool:
        """Call a service; a failure never stops the rest."""
        if not entities:
            return True
        try:
            await self.hass.services.async_call(
                domain, service, {"entity_id": entities, **data}, blocking=True
            )
        except Exception as err:  # noqa: BLE001
            _LOGGER.error("%s.%s failed for %s: %s", domain, service, entities, err)
            return False
        return True

    async def _each(
        self, domain: str, service: str, entities: list[str], **data: Any
    ) -> None:
        """Call a service for each entity, so that one failure stays alone."""
        await asyncio.gather(
            *(self._call(domain, service, entity, **data) for entity in entities)
        )

    async def _tell(
        self, message: str, level: str, title: str = "Alarme"
    ) -> None:
        """Write in the journal and notify the phones."""
        await self.engine.log_alarm(message, level, title)

    def _code(self) -> dict[str, str]:
        code = self.config["common"]["code"]
        return {"code": code} if code else {}

    async def _arm(self, mode: str, reason: str, level: str) -> None:
        """Arm, then check that it worked."""
        self._arming_until = dt_util.utcnow() + timedelta(minutes=10)
        service = f"alarm_{mode.replace('armed', 'arm')}"
        await self._call(
            "alarm_control_panel", service, self.engine.alarm, **self._code()
        )

        @callback
        def check() -> None:
            if self._arming_until and self.state in (DISARMED, *INVALID):
                self._arming_until = None
                self._run(self._tell("L'alarme n'a pas pu s'activer", "critical"))

        self._later(CHECK_AFTER, check)
        if self._arming_until:
            await self._tell(f"Activation en mode {MODE_NAMES[mode]} : {reason}", level)

    async def _disarm(self, reason: str, level: str) -> None:
        """Disarm, then check that it worked."""
        self._arming_until = None
        await self._call(
            "alarm_control_panel", "alarm_disarm", self.engine.alarm, **self._code()
        )

        @callback
        def check() -> None:
            if self.state != DISARMED:
                text = "L'alarme n'a pas pu se désactiver. Vérifie le code dans l'appli"
                self._run(self._tell(text, "critical"))

        if self.state != DISARMED:
            self._later(CHECK_AFTER, check)
        await self._tell(f"Désactivation : {reason}", level)

    @callback
    def _alarmo_failed(self, event: Event) -> None:
        """Say which door prevents Alarmo from arming."""
        if not self._arming_until or dt_util.utcnow() > self._arming_until:
            return
        self._arming_until = None
        names = [self._name(s) for s in event.data.get("sensors") or []]
        text = "L'alarme n'a pas pu s'activer"
        if names:
            text += f". Ouvert : {', '.join(names)}"
        self._run(self._tell(text, "critical"))

    def _name(self, entity_id: str) -> str:
        state = self.hass.states.get(entity_id)
        return state.name if state else entity_id

    # ---------- Departure and arrival ----------

    @callback
    def _read_person(self, entity_id: str) -> tuple[bool | None, bool | None]:
        """Return where the person was and is; an unknown place changes nothing."""
        state = self.hass.states.get(entity_id)
        before = self._home.get(entity_id)
        if state is None or state.state in INVALID:
            return before, before
        self._home[entity_id] = state.state == STATE_HOME
        return before, self._home[entity_id]

    def _nobody_home(self) -> bool:
        """Tell whether everyone is known to be away."""
        people = self.config["common"]["people"]
        return bool(people) and all(self._home.get(p) is False for p in people)

    @callback
    def _person_moved(self, event: Event) -> None:
        """React when someone leaves or comes back."""
        entity_id = event.data["entity_id"]
        was_empty = self._nobody_home()
        before, after = self._read_person(entity_id)
        if before is None or before == after:
            return
        if after:
            self._cancel_leave()
            since, self._empty_since = self._empty_since, None
            # Unknown after a restart: the house was already empty.
            long_enough = since is None or dt_util.utcnow() - since >= REAL_ABSENCE
            if self.config["arrival"]["enabled"] and was_empty and long_enough:
                if self._arrival_covers_allowed():
                    self._run(self._arrival_covers())
                if self.hass.states.is_state("sun.sun", "below_horizon"):
                    self._arrival_lights()
            if self.config["arrival"]["enabled"] and self.state != DISARMED:
                name = self._name(entity_id)
                self._run(
                    self._disarm(
                        f"{name} est de retour", self.config["arrival"]["notify"]
                    )
                )
            return
        if self._nobody_home():
            self._empty_since = dt_util.utcnow()
        if self.config["departure"]["enabled"] and self._nobody_home():
            self._cancel_leave()
            delay = self.config["departure"]["delay"]
            if not delay:
                self._everyone_left()
                return

            @callback
            def left(_now: datetime) -> None:
                self._leave = None
                self._everyone_left()

            self._leave = async_call_later(self.hass, delay * 60, left)

    def _arrival_covers_allowed(self) -> bool:
        """Tell whether the covers may move at this time."""
        arrival = self.config["arrival"]
        if arrival["covers_when"] == "day":
            return self.hass.states.is_state("sun.sun", "above_horizon")
        if arrival["covers_when"] == "hours":
            schedule = {**arrival, "enabled": True, "days": EVERY_DAY}
            return in_schedule(schedule, dt_util.now())
        return True

    async def _arrival_covers(self) -> None:
        """Put each cover at its own position."""
        covers = self.config["arrival"]["covers"]
        await asyncio.gather(
            *(self._move_cover(cover, place) for cover, place in covers.items())
        )

    @callback
    def _arrival_lights(self) -> None:
        """Light the house, and keep these lights when the simulation stops."""
        lights = self.config["arrival"]["turn_on"]
        self.engine.presence.let_go(lights)
        self.engine.lighting.let_go(lights)
        self._run(self._each("homeassistant", "turn_on", lights))

    @callback
    def _everyone_left(self) -> None:
        if self._nobody_home() and not self.in_alert:
            self._run(self._switch_off())
        # Do not touch an alarm that is already set for an empty house, or ringing.
        if self._nobody_home() and self.state not in (
            *GONE_MODES,
            "arming",
            "pending",
            "triggered",
        ):
            self._run(
                self._arm(
                    "armed_away",
                    "tout le monde est parti",
                    self.config["departure"]["notify"],
                )
            )

    async def _switch_off(self) -> None:
        """Turn off what was left on, but not what the simulation turned on."""
        await self._each(
            "homeassistant",
            "turn_off",
            [
                entity
                for entity in self.config["departure"]["turn_off"]
                if is_on(self.hass.states.get(entity))
                and not self.engine.presence.lit(entity)
                and entity not in self.engine.lighting.until
            ],
        )

    @callback
    def _cancel_leave(self) -> None:
        if self._leave:
            self._leave()
            self._leave = None

    # ---------- Night ----------

    def _busy(self) -> list[str]:
        """List the sensors that still see someone."""
        return [
            sensor
            for sensor in self.config["night"]["sensors"]
            if (state := self.hass.states.get(sensor)) and state.state == STATE_ON
        ]

    @callback
    def _night(self, now: datetime) -> None:
        """Handle the bedtime."""
        night = self.config["night"]
        if dt_util.as_local(now).weekday() not in night["days"]:
            return
        if self.state in GONE_MODES:
            if night["covers_away"]:
                self._close_for_night()
            return
        if not self._busy():
            self._go_to_bed()
            return
        if not night["wait"]:
            self._run(
                self._tell("Pas activée pour la nuit : une pièce est occupée", "off")
            )
            return
        self._stop_waiting()
        deadline = dt_util.utcnow() + timedelta(hours=WAIT_HOURS)

        @callback
        def look(_now: datetime) -> None:
            current = dt_util.utcnow()
            if current > deadline or self.state in GONE_MODES:
                self._stop_waiting()
                return
            states = [self.hass.states.get(s) for s in self.config["night"]["sensors"]]
            if self._busy() or any(
                s and current - s.last_changed < QUIET for s in states
            ):
                return
            self._stop_waiting()
            self._go_to_bed()

        self._waiting = async_track_time_interval(
            self.hass, look, timedelta(minutes=1)
        )

    @callback
    def _stop_waiting(self) -> None:
        if self._waiting:
            self._waiting()
            self._waiting = None

    @callback
    def _close_for_night(self) -> None:
        """Close the covers, unless somebody may need them open."""
        if self._smoky:
            return
        covers = [
            cover
            for cover in self.config["night"]["covers"]
            if not self.engine.presence.controls(cover)
        ]
        self._run(self._each("cover", "close_cover", covers))

    @callback
    def _go_to_bed(self) -> None:
        night = self.config["night"]
        self._close_for_night()
        if self.state == DISARMED:
            self._run(self._arm(night["mode"], "c'est l'heure", night["notify"]))

    # ---------- Morning ----------

    @callback
    def _morning_motion(self, event: Event) -> None:
        """Start the day at the first movement."""
        old, new = event.data["old_state"], event.data["new_state"]
        if not new or new.state != STATE_ON or not old or old.state == STATE_ON:
            return
        entity_id = event.data["entity_id"]

        @callback
        def confirm() -> None:
            state = self.hass.states.get(entity_id)
            if state and state.state == STATE_ON:
                self._wake_up()

        # Ignore a blip of the sensor.
        self._later(1, confirm)

    @callback
    def _wake_up(self) -> None:
        morning, now = self.config["morning"], dt_util.now()
        today = now.date().isoformat()
        if (
            not morning["enabled"]
            or self._morning_done == today
            or self.state not in ("armed_home", "armed_night")
            or not in_schedule({**morning, "enabled": True}, now)
        ):
            return
        self._morning_done = today
        self._run(self._disarm("bonjour", morning["notify"]))
        self._run(self._morning_actions())

    async def _morning_actions(self) -> None:
        """Open the house."""
        morning = self.config["morning"]
        self.engine.lighting.let_go(morning["turn_on"])
        await asyncio.gather(
            *(self._move_cover(c, morning["position"]) for c in morning["covers"]),
            self._each("homeassistant", "turn_on", morning["turn_on"]),
        )
        media = morning["media"]
        if morning["player"] and media:
            await asyncio.sleep(morning["delay"])
            await self._call(
                "media_player",
                "play_media",
                morning["player"],
                media_content_id=media["id"],
                media_content_type=media["type"],
            )

    async def _move_cover(self, cover: str, position: int) -> None:
        """Go to a position; without that feature, only open or close."""
        state = self.hass.states.get(cover)
        features = (state and state.attributes.get("supported_features")) or 0
        if position == 0:
            await self._call("cover", "close_cover", cover)
        elif position < 100 and int(features) & 4:
            await self._call("cover", "set_cover_position", cover, position=position)
        else:
            await self._call("cover", "open_cover", cover)

    # ---------- Siren and smoke ----------

    @callback
    def _alarm_changed(self, event: Event) -> None:
        """React when the alarm rings or stops."""
        old, new = event.data["old_state"], event.data["new_state"]
        if new is None or new.state != "triggered":
            # Keep going when the alarm is only out of reach.
            if new is None or new.state not in INVALID:
                self.stop_signal("siren")
            if new is not None and new.state == DISARMED:
                self._alert_ids.pop("siren", None)
            return
        if old is None or old.state == "triggered" or not self.config["siren"]["enabled"]:
            return
        self._start_signal("siren")
        sensors = new.attributes.get("open_sensors")
        names = [self._name(s) for s in sensors] if isinstance(sensors, dict) else []
        text = "L'alarme sonne" + (f" : {', '.join(names)}" if names else "")
        self._alert_ids["siren"] = uuid4().hex
        self._announce(self._alert_ids["siren"], text, self.config["siren"]["notify"])

    @callback
    def _announce(self, alert_id: str, text: str, level: str) -> None:
        """Send the alert with its buttons, then the pictures."""
        source = self.engine.likely_camera()
        first = self._run(
            self.engine.log_alarm(
                text,
                level,
                actions=self.engine.alarm_actions(alert_id, source),
                source=source,
            )
        )
        if self.config["siren"]["photos"] and level != "off":
            # The alert already rang: the pictures do not have to.
            quiet = "silent" if level == "silent" else "normal"
            test = alert_id == self._alert_ids.get("test")
            text = "Essai de photo" if test else "Photo pendant l'alarme"
            self._run(self.engine.alarm_photos(alert_id, quiet, first, text))

    @callback
    def phone_action(self, alert_id: str, false_alarm: bool) -> None:
        """Handle "Couper la sirène" and "Fausse alerte"."""
        block = next((b for b, i in self._alert_ids.items() if i == alert_id), None)
        if block is None:
            text = "Cette alerte est terminée. Ouvre l'appli pour agir sur l'alarme"
            self._run(self._tell(text, "normal"))
        elif block == "test":
            name = "Fausse alerte" if false_alarm else "Couper la sirène"
            self._run(self._tell(f"Essai réussi : le bouton « {name} » marche", "normal"))
        elif false_alarm and block == "siren":
            self.stop_signal("siren")
            self._run(self._disarm("fausse alerte", "silent"))
        else:
            self.stop_signal(block)
            self._run(self._tell("Sirène coupée depuis le téléphone", "silent"))

    @callback
    def test_alert(self) -> None:
        """Send what an intrusion sends, without any noise."""
        self._alert_ids["test"] = uuid4().hex
        text = "Essai : voici ce que tu recevras si l'alarme sonne"
        self._announce(self._alert_ids["test"], text, "normal")

    @callback
    def _check_smoke(self, _event: Event | None = None) -> None:
        """React to smoke, whatever the alarm does.

        A detector that stops answering during a fire still counts as smoke.
        """
        smoke = self.config["smoke"]
        states = {s: self.hass.states.get(s) for s in smoke["sensors"]}
        self._smoky = {
            sensor
            for sensor in self._smoky
            if sensor in states
            and not (states[sensor] and states[sensor].state == STATE_OFF)
        }
        fresh = [
            sensor
            for sensor, state in states.items()
            if state and state.state == STATE_ON and sensor not in self._smoky
        ]
        if not self._smoky and not fresh:
            self.stop_signal("smoke")
            return
        if not fresh:
            return
        self._smoky.update(fresh)
        self._start_signal("smoke")
        self._alert_ids["smoke"] = uuid4().hex
        names = ", ".join(self._name(sensor) for sensor in fresh)
        self._run(
            self.engine.log_alarm(
                f"Fumée détectée : {names}",
                smoke["notify"],
                "Fumée",
                actions=self.engine.alarm_actions(
                    self._alert_ids["smoke"], None, false_alarm=False
                ),
            )
        )

    @property
    def ringing(self) -> list[str]:
        """List the blocks that are making noise or light."""
        return list(self._signals)

    def uses(self, entity_id: str) -> bool:
        """Tell whether a running alert controls this device."""
        return any(
            entity_id in self.config[block]["turn_on"]
            or entity_id in self.config[block]["blink"]
            for block in self._signals
        )

    @callback
    def switch(self, service: str, entity_id: str) -> None:
        """Turn a device on or off without waiting."""
        self._run(self._call("homeassistant", service, entity_id))

    @property
    def in_alert(self) -> bool:
        """Tell whether an alert needs the lights and the covers."""
        return bool(self._signals or self._smoky)

    @callback
    def _start_signal(self, block: str) -> None:
        self.stop_signal(block)
        self._signals[block] = self._run(self._signal(block))
        self.engine.refresh_page()

    @callback
    def stop_signal(self, block: str) -> None:
        """Stop the noise and the lights of a block."""
        if task := self._signals.pop(block, None):
            task.cancel()
            self.engine.refresh_page()
            self.engine.presence.tick_soon()

    async def _signal(self, block: str) -> None:
        """Turn on, blink, press and open until it is stopped."""
        config = deepcopy(self.config[block])
        # A siren never stays on; the rest only stops when it is asked.
        to_stop = [
            entity
            for entity in config["turn_on"]
            if entity.startswith("siren.")
            or (config["turn_off"] and self._is_off(entity))
        ]
        try:
            await asyncio.gather(
                self._each("homeassistant", "turn_on", config["turn_on"]),
                self._press(config["buttons"], config["presses"]),
                self._each("cover", "open_cover", config.get("covers", [])),
                self._blink(config["blink"]),
            )
            # Wait for the end of the alert.
            await asyncio.Event().wait()
        finally:
            self.hass.async_create_task(
                self._each(
                    "homeassistant",
                    "turn_off",
                    list(dict.fromkeys([*to_stop, *config["blink"]])),
                )
            )

    def _is_off(self, entity_id: str) -> bool:
        state = self.hass.states.get(entity_id)
        return state is not None and state.state == STATE_OFF

    async def _press(self, buttons: list[str], times: int) -> None:
        for index in range(times):
            if index:
                await asyncio.sleep(PRESS_INTERVAL)
            await asyncio.gather(
                *(self._call(b.split(".")[0], "press", b) for b in buttons)
            )

    async def _blink(self, entities: list[str]) -> None:
        while entities:
            await self._each("homeassistant", "turn_on", entities)
            await asyncio.sleep(1)
            await self._each("homeassistant", "turn_off", entities)
            await asyncio.sleep(1)

    async def test(self, block: str) -> None:
        """Try the actions of a block, without touching the alarm."""
        if block == "morning":
            self._run(self._morning_actions())
            return
        if block == "departure":
            self._run(self._switch_off())
            return
        if block == "arrival":
            self._run(self._arrival_covers())
            self._arrival_lights()
            return
        if block in self._signals:
            return
        was_off = [e for e in self.config[block]["turn_on"] if self._is_off(e)]
        self._start_signal(block)
        task = self._signals[block]

        @callback
        def end() -> None:
            # Unless a real alert started in the meantime.
            if self._signals.get(block) is task and not (
                block == "smoke" and self._smoky
            ):
                self.stop_signal(block)
                self._run(self._each("homeassistant", "turn_off", was_off))

        self._later(TEST_SECONDS, end)


assert set(MODE_NAMES) == set(ARMED_MODES)
