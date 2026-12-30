"""What the entities of the simulation have in common."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity import Entity

from . import AlertConfigEntry
from .const import DOMAIN
from .presence.const import SIGNAL_UPDATE


class PresenceEntity(Entity):
    """An entity that follows the simulation."""

    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, entry: AlertConfigEntry, key: str) -> None:
        """Attach the entity to the engine."""
        self.engine = entry.runtime_data.presence
        self._attr_translation_key = key
        self._attr_unique_id = f"{entry.entry_id}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name="Sécurité maison",
            entry_type=DeviceEntryType.SERVICE,
        )

    async def async_added_to_hass(self) -> None:
        """Follow the engine."""
        self.async_on_remove(
            async_dispatcher_connect(
                self.hass, SIGNAL_UPDATE, self.async_write_ha_state
            )
        )
