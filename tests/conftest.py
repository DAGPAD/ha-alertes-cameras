"""Shared fixtures: two fake cameras, an alarm and two phones."""

from unittest.mock import AsyncMock, patch

import pytest
from homeassistant.components.camera import Image
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.setup import async_setup_component
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_mock_service,
)


@pytest.fixture
async def house(hass, enable_custom_integrations, hass_ws_client):
    """Set up the integration in a small house."""
    hass.config.components.update({"camera", "frontend", "panel_custom"})
    await async_setup_component(hass, "http", {})
    await async_setup_component(hass, "websocket_api", {})
    reolink = MockConfigEntry(domain="reolink")
    reolink.add_to_hass(hass)
    devices, entities = dr.async_get(hass), er.async_get(hass)
    for name in ("Entrée", "Jardin"):
        device = devices.async_get_or_create(
            config_entry_id=reolink.entry_id, identifiers={("reolink", name)}, name=name
        )
        for kind in ("person", "vehicle", "sleep"):
            entity = entities.async_get_or_create(
                "binary_sensor",
                "reolink",
                f"{name}_{kind}",
                config_entry=reolink,
                device_id=device.id,
                translation_key=kind,
                original_name=kind,
                suggested_object_id=f"{name}_{kind}",
            )
            hass.states.async_set(entity.entity_id, "off")
        for stream in ("sub", "snapshots_sub", "main"):
            entities.async_get_or_create(
                "camera",
                "reolink",
                f"{name}_{stream}",
                config_entry=reolink,
                device_id=device.id,
                suggested_object_id=f"{name}_{stream}",
            )
    # Home, away and night.
    hass.states.async_set("alarm_control_panel.a", "disarmed", {"supported_features": 7})
    phones = {}
    for name, maker in (("iPhone Test", "Apple"), ("Pixel", "Google")):
        entry = MockConfigEntry(
            domain="mobile_app",
            title=name,
            data={"device_name": name, "manufacturer": maker},
        )
        entry.add_to_hass(hass)
        phones[maker] = entry.entry_id
    calls = {
        "Apple": async_mock_service(hass, "notify", "mobile_app_iphone_test"),
        "Google": async_mock_service(hass, "notify", "mobile_app_pixel"),
    }
    entry = MockConfigEntry(domain="alertes_cameras")
    entry.add_to_hass(hass)
    with (
        patch("custom_components.alertes_cameras.panel_custom.async_register_panel"),
        patch(
            "custom_components.alertes_cameras.engine.async_get_image",
            AsyncMock(return_value=Image("image/jpeg", b"photo")),
        ) as picture,
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
        engine = entry.runtime_data
        engine.update_settings({"phones": list(phones.values())})

        async def detect(entity_id="binary_sensor.entree_person"):
            hass.states.async_set(entity_id, "off")
            hass.states.async_set(entity_id, "on")
            await hass.async_block_till_done()

        yield type(
            "House",
            (),
            {
                "entry": entry,
                "engine": engine,
                "calls": calls,
                "phones": phones,
                "picture": picture,
                "detect": staticmethod(detect),
            },
        )
