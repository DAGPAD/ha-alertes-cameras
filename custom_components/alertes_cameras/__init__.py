"""Alarm routines, presence simulation and alerts of the Reolink cameras."""

from __future__ import annotations

from pathlib import Path

from homeassistant.components import frontend, panel_custom
from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.storage import Store
from homeassistant.helpers.typing import ConfigType
from homeassistant.loader import async_get_integration

from . import api
from .const import DOMAIN, PANEL_PATH
from .engine import AlertEngine
from .presence import api as presence_api
from .presence.const import STORE_KEY

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)
PLATFORMS = [Platform.BINARY_SENSOR, Platform.SELECT, Platform.SWITCH]
PANEL_URL = f"/{DOMAIN}/panel.js"
PRESENCE_URL = f"/{DOMAIN}/presence.js"

type AlertConfigEntry = ConfigEntry[AlertEngine]


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Serve the settings page."""
    folder = Path(__file__).parent / "frontend"
    await hass.http.async_register_static_paths(
        [
            StaticPathConfig(PANEL_URL, str(folder / "panel.js"), False),
            StaticPathConfig(PRESENCE_URL, str(folder / "presence.js"), False),
        ]
    )
    api.async_register(hass)
    presence_api.async_register(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: AlertConfigEntry) -> bool:
    """Start the alerts and add the page to the menu."""
    if entry.title == "Alertes caméras":
        # Name used before version 2.
        hass.config_entries.async_update_entry(entry, title="Sécurité maison")
    engine = AlertEngine(hass, entry)
    await engine.async_load()
    entry.runtime_data = engine
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    engine.async_start()
    integration = await async_get_integration(hass, DOMAIN)
    await panel_custom.async_register_panel(
        hass,
        frontend_url_path=PANEL_PATH,
        webcomponent_name="alertes-cameras-panel",
        sidebar_title="Sécurité maison",
        sidebar_icon="mdi:shield-home",
        module_url=f"{PANEL_URL}?v={integration.version}",
        require_admin=False,
    )
    return True


async def async_unload_entry(hass: HomeAssistant, entry: AlertConfigEntry) -> bool:
    """Stop the alerts and remove the page."""
    if unloaded := await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        frontend.async_remove_panel(hass, PANEL_PATH)
        await entry.runtime_data.async_stop()
    return unloaded


async def async_remove_entry(hass: HomeAssistant, entry: AlertConfigEntry) -> None:
    """Delete the saved settings."""
    await Store(hass, 1, DOMAIN).async_remove()
    await Store(hass, 1, STORE_KEY).async_remove()
