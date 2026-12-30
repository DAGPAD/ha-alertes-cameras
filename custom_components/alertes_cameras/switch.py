"""Switch that pauses all the alerts, for dashboards and automations."""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import AlertConfigEntry
from .const import DOMAIN, SIGNAL_UPDATE


async def async_setup_entry(
    hass: HomeAssistant,
    entry: AlertConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the switch."""
    async_add_entities([AlertsSwitch(entry)])


class AlertsSwitch(SwitchEntity):
    """On while the alerts can be sent."""

    _attr_has_entity_name = True
    _attr_should_poll = False
    _attr_translation_key = "alerts"
    _attr_icon = "mdi:cctv"

    def __init__(self, entry: AlertConfigEntry) -> None:
        """Attach the switch to the engine."""
        self.engine = entry.runtime_data
        self._attr_unique_id = f"{entry.entry_id}_alerts"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name="Alertes caméras",
            entry_type=DeviceEntryType.SERVICE,
        )

    @property
    def is_on(self) -> bool:
        """Read the value."""
        return not self.engine.paused

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Resume the alerts."""
        self.engine.pause(0)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Pause the alerts until they are resumed."""
        self.engine.pause(None)

    async def async_added_to_hass(self) -> None:
        """Follow the engine."""
        self.async_on_remove(
            async_dispatcher_connect(
                self.hass, SIGNAL_UPDATE, self.async_write_ha_state
            )
        )
