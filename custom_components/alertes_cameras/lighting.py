"""Turn lights on when a camera sees somebody, then off again."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import TYPE_CHECKING, Any

from homeassistant.components.automation import (
    automations_with_device,
    automations_with_entity,
)
from homeassistant.const import STATE_OFF, STATE_ON, STATE_UNAVAILABLE
from homeassistant.core import CALLBACK_TYPE, Event, HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.event import (
    async_call_later,
    async_track_state_change_event,
)
from homeassistant.helpers.start import async_at_started
from homeassistant.util import dt as dt_util

from .rules import in_schedule

if TYPE_CHECKING:
    from .engine import AlertEngine

DEFAULT: dict[str, Any] = {
    "enabled": False,
    "lights": [],
    "kinds": ["person"],
    "minutes": 5,
    # night (while the sun is down), hours or always.
    "when": "night",
    "start": "22:00",
    "end": "06:00",
}
TEST_SECONDS = 10
RETRY_SECONDS = 60
GIVE_UP = timedelta(hours=1)


class Lighting:
    """The lights of each camera.

    Only a light that was turned on here is turned off here.
    """

    def __init__(self, engine: AlertEngine) -> None:
        """Start with everything off."""
        self.engine = engine
        self.hass: HomeAssistant = engine.hass
        self.config: dict[str, dict[str, Any]] = {}
        # Lights turned on here, and when they go off.
        self.until: dict[str, str] = {}
        self._timers: dict[str, CALLBACK_TYPE] = {}
        self._unsub: CALLBACK_TYPE | None = None

    def camera(self, device_id: str) -> dict[str, Any]:
        """Return the settings of a camera."""
        return {**DEFAULT, **self.config.get(device_id, {})}

    @callback
    def load(self, data: dict[str, Any]) -> None:
        """Read what was saved."""
        self.config = data.get("cameras", {})
        self.until = data.get("until", {})

    def data(self) -> dict[str, Any]:
        """Return what must be saved."""
        return {"cameras": self.config, "until": self.until}

    @callback
    def async_start(self) -> None:
        """Follow the lights, and finish what was running before a restart."""
        self._follow()

        @callback
        def ready(_hass: HomeAssistant) -> None:
            for light, until in list(self.until.items()):
                if light not in self._timers:
                    left = dt_util.parse_datetime(until) - dt_util.utcnow()
                    self._schedule(light, max(1, left.total_seconds()))

        self.engine.entry.async_on_unload(async_at_started(self.hass, ready))

    @callback
    def stop(self) -> None:
        """Stop the timers; the lights are kept in memory."""
        if self._unsub:
            self._unsub()
            self._unsub = None
        while self._timers:
            self._timers.popitem()[1]()

    @callback
    def update(self, device_id: str, changes: dict[str, Any]) -> None:
        """Change a camera."""
        self.config[device_id] = {**self.camera(device_id), **changes}
        self._follow()

    @callback
    def _follow(self) -> None:
        if self._unsub:
            self._unsub()
        lights = {light for c in self.config.values() for light in c["lights"]}
        self._unsub = async_track_state_change_event(
            self.hass, list(lights | set(self.until)), self._light_changed
        )

    # ---------- On ----------

    @callback
    def detected(self, entry: er.RegistryEntry) -> None:
        """React to a camera."""
        config = self.camera(entry.device_id)
        if (
            config["enabled"]
            and self.engine.kind(entry) in config["kinds"]
            and self._time_is_right(config)
        ):
            self._light_up(config["lights"], config["minutes"] * 60)

    def _time_is_right(self, config: dict[str, Any]) -> bool:
        if config["when"] == "night":
            return self.hass.states.is_state("sun.sun", "below_horizon")
        if config["when"] == "hours":
            schedule = {**config, "enabled": True, "days": [0, 1, 2, 3, 4, 5, 6]}
            return in_schedule(schedule, dt_util.now())
        return True

    @callback
    def test(self, device_id: str) -> None:
        """Turn the lights on for a few seconds, at any time."""
        self._light_up(self.camera(device_id)["lights"], TEST_SECONDS)

    @callback
    def _light_up(self, lights: list[str], seconds: float) -> None:
        for light in lights:
            state = self.hass.states.get(light)
            if (
                state is None
                or state.state == STATE_UNAVAILABLE
                # A siren block is using it, perhaps to make it blink.
                or self.engine.routines.uses(light)
            ):
                continue
            if light not in self.until:
                if state.state == STATE_ON:
                    # Somebody else wants it on.
                    continue
                self._call("turn_on", light)
            end = dt_util.utcnow() + timedelta(seconds=seconds)
            before = self.until.get(light)
            if before and dt_util.parse_datetime(before) > end:
                continue
            self.until[light] = end.isoformat()
            self._schedule(light, seconds)
            self.engine.save()

    @callback
    def _call(self, service: str, light: str) -> None:
        self.engine.routines.switch(service, light)

    # ---------- Off ----------

    @callback
    def _schedule(self, light: str, seconds: float) -> None:
        if cancel := self._timers.pop(light, None):
            cancel()

        @callback
        def end(_now: datetime) -> None:
            self._timers.pop(light, None)
            self._end(light)

        self._timers[light] = async_call_later(self.hass, seconds, end)

    @callback
    def let_go(self, lights: list[str]) -> None:
        """Forget lights that must stay as they are."""
        for light in lights:
            if cancel := self._timers.pop(light, None):
                cancel()
            if self.until.pop(light, None):
                self.engine.save()

    def _still_there(self, light: str) -> int:
        """Return how many minutes to add while somebody is still seen."""
        return max(
            (
                config["minutes"]
                for device_id in self.config
                if (config := self.camera(device_id))["enabled"]
                and light in config["lights"]
                and self.engine.sees(device_id, config["kinds"])
                and self._time_is_right(config)
            ),
            default=0,
        )

    @callback
    def _end(self, light: str) -> None:
        state = self.hass.states.get(light)
        now = dt_util.utcnow()
        if state and state.state == STATE_UNAVAILABLE:
            if now - dt_util.parse_datetime(self.until[light]) < GIVE_UP:
                self._schedule(light, RETRY_SECONDS)
                return
        elif minutes := self._still_there(light):
            self.until[light] = (now + timedelta(minutes=minutes)).isoformat()
            self._schedule(light, minutes * 60)
            return
        elif (
            state
            and state.state == STATE_ON
            and not self.engine.routines.uses(light)
            and not self.engine.presence.adopt(light)
        ):
            self._call("turn_off", light)
        self.let_go([light])

    @callback
    def _light_changed(self, event: Event) -> None:
        """Leave a light alone once somebody turned it off."""
        old, new = event.data["old_state"], event.data["new_state"]
        if old and new and old.state == STATE_ON and new.state == STATE_OFF:
            self.let_go([event.data["entity_id"]])

    # ---------- What the page shows ----------

    def automations(self) -> list[dict[str, str]]:
        """List the automations that already link these cameras and lights."""
        registry = er.async_get(self.hass)
        found: set[str] = set()
        for device_id, config in self.config.items():
            cameras = set(automations_with_device(self.hass, device_id))
            for entity_id in self.engine.detections:
                entry = registry.async_get(entity_id)
                if entry and entry.device_id == device_id:
                    cameras.update(automations_with_entity(self.hass, entity_id))
            for light in config["lights"]:
                linked = set(automations_with_entity(self.hass, light))
                entry = registry.async_get(light)
                if entry and entry.device_id:
                    linked.update(automations_with_device(self.hass, entry.device_id))
                found |= cameras & linked
        states = [self.hass.states.get(entity_id) for entity_id in sorted(found)]
        return [{"entity_id": s.entity_id, "name": s.name.strip()} for s in states if s]
