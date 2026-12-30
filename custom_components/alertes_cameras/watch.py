"""Notice the detectors and cameras that stop working."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import TYPE_CHECKING, Any

from homeassistant.const import STATE_ON, STATE_UNAVAILABLE, EntityCategory
from homeassistant.core import HomeAssistant, State, callback
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.util import dt as dt_util

if TYPE_CHECKING:
    from .engine import AlertEngine

# Detectors that protect the house, found without any setting.
CLASSES = {
    "carbon_monoxide",
    "door",
    "garage_door",
    "gas",
    "heat",
    "moisture",
    "motion",
    "occupancy",
    "opening",
    "smoke",
    "window",
}
# Phones, and the cameras that are already followed as a whole.
OTHER_PLATFORMS = {"mobile_app", "reolink"}
INTERVAL = timedelta(minutes=5)
# A battery must go clearly up again before it counts as new.
RECOVERED = 5
NAMES_SHOWN = 6


def enumerate_names(names: list[str]) -> str:
    """Write a list of names that stays short."""
    more = len(names) - NAMES_SHOWN
    if more <= 1:
        return ", ".join(names)
    return f"{', '.join(names[:NAMES_SHOWN])} et {more} autres"


class DeviceWatch:
    """The flat batteries and the devices that do not answer."""

    def __init__(self, engine: AlertEngine) -> None:
        """Start without any known problem."""
        self.engine = engine
        self.hass: HomeAssistant = engine.hass
        # Problems already announced: device -> "lost" and "battery".
        self.alerted: dict[str, list[str]] = {}

    @property
    def config(self) -> dict[str, Any]:
        """Return the settings."""
        return self.engine.routines.config["watch"]

    @callback
    def async_start(self) -> None:
        """Check regularly."""

        async def check(_now: datetime) -> None:
            await self.async_check()

        self.engine.entry.async_on_unload(
            async_track_time_interval(self.hass, check, INTERVAL)
        )

    # ---------- What is watched ----------

    def _groups(self) -> dict[str, dict[str, Any]]:
        """Group the watched entities by device."""
        registry = er.async_get(self.hass)
        devices = dr.async_get(self.hass)
        groups: dict[str, dict[str, Any]] = {}

        def add(entity_id: str, kind: str) -> None:
            entry = registry.async_get(entity_id)
            device = (
                devices.async_get(entry.device_id)
                if entry and entry.device_id
                else None
            )
            state = self.hass.states.get(entity_id)
            key = device.id if device else entity_id
            name = device and (device.name_by_user or device.name)
            group = groups.setdefault(
                key,
                {
                    "name": name or (state.name if state else entity_id),
                    "device": device.id if device else None,
                    "kind": kind,
                    "entities": [],
                },
            )
            if entity_id not in group["entities"]:
                group["entities"].append(entity_id)

        for entity_id in self.engine.detections:
            add(entity_id, "camera")
        blocks = self.engine.routines.config
        for entity_id in blocks["smoke"]["sensors"]:
            add(entity_id, "smoke")
        for block in ("siren", "smoke"):
            for entity_id in [*blocks[block]["turn_on"], *blocks[block]["buttons"]]:
                if entity_id.startswith(("siren.", "button.")):
                    add(entity_id, "siren")
        for block in ("night", "morning"):
            for entity_id in blocks[block]["sensors"]:
                add(entity_id, "detector")
        for entry in registry.entities.values():
            if (
                entry.domain == "binary_sensor"
                and entry.device_id
                and not entry.disabled_by
                and not entry.hidden_by
                and entry.platform not in OTHER_PLATFORMS
                and entry.entity_category is not EntityCategory.DIAGNOSTIC
                and (kind := entry.device_class or entry.original_device_class)
                in CLASSES
            ):
                add(entry.entity_id, "smoke" if kind == "smoke" else "detector")
        return groups

    def _battery(self, device_id: str | None) -> tuple[int | None, bool]:
        """Return the charge in percent, and whether the device says it is low."""
        charges, low = [], False
        entries = (
            er.async_entries_for_device(er.async_get(self.hass), device_id)
            if device_id
            else []
        )
        for entry in entries:
            if (entry.device_class or entry.original_device_class) != "battery":
                continue
            state = self.hass.states.get(entry.entity_id)
            if state is None:
                continue
            if entry.domain == "binary_sensor":
                low = low or state.state == STATE_ON
            elif entry.domain == "sensor":
                try:
                    charges.append(round(float(state.state)))
                except (ValueError, OverflowError):
                    continue
        return min(charges, default=None), low

    @staticmethod
    def _silent_since(states: list[State | None]) -> datetime | None:
        """Return since when nothing answers; None if something does."""
        if any(s is not None and s.state != STATE_UNAVAILABLE for s in states):
            return None
        return max(
            (s.last_changed for s in states if s is not None),
            # The entity was removed from Home Assistant.
            default=dt_util.utc_from_timestamp(0),
        )

    def devices(self) -> list[dict[str, Any]]:
        """Describe every device, the ones with a problem first."""
        config = self.config
        result = []
        for key, group in self._groups().items():
            charge, low = self._battery(group["device"])
            since = self._silent_since(
                [self.hass.states.get(e) for e in group["entities"]]
            )
            result.append(
                {
                    "id": key,
                    "name": group["name"],
                    "kind": group["kind"],
                    "watched": key not in config["ignored"],
                    "battery": charge,
                    "low": low or (charge is not None and charge <= config["battery"]),
                    "lost": since is not None,
                    "since": since.isoformat() if since and since.year > 1970 else None,
                    "long": since is not None
                    and dt_util.utcnow() - since >= timedelta(minutes=config["delay"]),
                }
            )
        return sorted(
            result,
            key=lambda d: (
                not (d["watched"] and (d["lost"] or d["low"])),
                d["name"].lower(),
            ),
        )

    # ---------- Every five minutes ----------

    async def async_check(self) -> None:
        """Announce the new problems, in a single notification."""
        config = self.config
        if not config["enabled"]:
            self.alerted = {}
            return
        lost, back, low = [], [], []
        before, self.alerted = self.alerted, {}
        for device in self.devices():
            if not device["watched"]:
                continue
            known, now = before.get(device["id"], []), []
            if "lost" in known:
                # Kept after a restart, when the waiting time starts again.
                if device["lost"]:
                    now.append("lost")
                else:
                    back.append(device["name"])
            elif device["long"]:
                now.append("lost")
                lost.append(device["name"])
            charge = device["battery"]
            if "battery" in known:
                unsure = device["lost"] or (
                    charge is not None and charge < config["battery"] + RECOVERED
                )
                if device["low"] or unsure:
                    now.append("battery")
            elif device["low"]:
                now.append("battery")
                low.append(
                    device["name"] + (f" ({charge} %)" if charge is not None else "")
                )
            if now:
                self.alerted[device["id"]] = now
        parts = []
        if lost:
            parts.append(f"Ne répond plus : {enumerate_names(lost)}")
        if low:
            parts.append(f"Pile faible : {enumerate_names(low)}")
        if parts:
            await self.engine.log_alarm(". ".join(parts), config["notify"], "Appareils")
        if back:
            level = "off" if config["notify"] == "off" else "silent"
            text = f"Répond de nouveau : {enumerate_names(back)}"
            await self.engine.log_alarm(text, level, "Appareils")
        if self.alerted != before:
            self.engine.save()
