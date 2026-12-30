"""Mode of the simulation, for dashboards and automations."""

from __future__ import annotations

from homeassistant.components.select import SelectEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import AlertConfigEntry
from .entity import PresenceEntity
from .presence.const import RUN_MODES


async def async_setup_entry(
    hass: HomeAssistant,
    entry: AlertConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the choice."""
    async_add_entities([ModeSelect(entry, "presence_mode")])


class ModeSelect(PresenceEntity, SelectEntity):
    """Off, automatic or running."""

    _attr_icon = "mdi:home-clock"
    _attr_options = RUN_MODES

    @property
    def current_option(self) -> str:
        """Read the value."""
        return self.engine.settings["mode"]

    async def async_select_option(self, option: str) -> None:
        """Change the value."""
        self.engine.update_settings({"mode": option})
