"""Tell whether the simulation is running right now."""

from __future__ import annotations

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import AlertConfigEntry
from .entity import PresenceEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: AlertConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the sensor."""
    async_add_entities([RunningSensor(entry, "presence_running")])


class RunningSensor(PresenceEntity, BinarySensorEntity):
    """On while the simulation runs."""

    _attr_device_class = BinarySensorDeviceClass.RUNNING

    @property
    def is_on(self) -> bool:
        """Read the value."""
        return self.engine.active
