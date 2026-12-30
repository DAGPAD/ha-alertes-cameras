"""What the settings page can ask."""

from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant.components import websocket_api
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.dispatcher import async_dispatcher_connect

from .const import (
    ARMED_MODES,
    AUTO,
    DOMAIN,
    FULL,
    LAMP_DOMAINS,
    RANDOM,
    RUN_MODES,
    SIGNAL_UPDATE,
    TV_DOMAIN,
)
from .engine import PresenceEngine


def whole(low: int, high: int) -> vol.All:
    """Accept a whole number between two limits."""
    return vol.All(int, vol.Range(low, high))


def entity(*domains: str) -> vol.Match:
    """Accept an entity of some domains."""
    return vol.Match(rf"^({'|'.join(domains)})\.[a-z0-9_]+$")


def fields(schema: dict[str, Any]) -> vol.Schema:
    """Accept a dictionary with exactly these keys."""
    return vol.Schema(schema, required=True)


TIME = vol.Match(r"^([01]\d|2[0-3]):[0-5]\d$")
# A cover that is still open at midnight would belong to the next day.
AFTERNOON = vol.Match(r"^(1[2-9]|2[0-3]):[0-5]\d$")
TEMPERATURE = vol.All(vol.Any(int, float), vol.Range(-40, 60))
DEVICE = entity(*LAMP_DOMAINS, TV_DOMAIN)
MOMENT = fields(
    {
        "type": vol.In(["clock", "sunrise", "sunset"]),
        "time": TIME,
        "offset": whole(-240, 240),
    }
)
SLOT = fields(
    {
        "id": vol.Match(r"^\w{1,40}$"),
        "name": vol.All(str, vol.Length(1, 40)),
        "enabled": bool,
        "days": [whole(0, 6)],
        "start": MOMENT,
        "end": MOMENT,
        "dark": bool,
        "devices": vol.Schema({DEVICE: vol.In([FULL, RANDOM])}),
    }
)
SEASON = {"open": MOMENT, "close": MOMENT, "earliest": TIME, "latest": AFTERNOON}
CHANGES = vol.Schema(
    {
        "mode": vol.In(RUN_MODES),
        "alarm_modes": [vol.In(ARMED_MODES)],
        "delay": whole(0, 240),
        "jitter": whole(0, 60),
        "stop_off": bool,
        "devices": vol.All([DEVICE], vol.Unique()),
        "slots": vol.All([SLOT], vol.Length(max=12)),
        "covers": vol.Schema(
            {entity("cover"): fields({"open": whole(10, 100), "shade": bool})}
        ),
        "season": vol.In([AUTO, "summer", "winter"]),
        "summer_from": whole(1, 12),
        "summer_to": whole(1, 12),
        "temp_entity": vol.Any(None, entity("sensor")),
        "winter": fields(
            {**SEASON, "cold": fields({"enabled": bool, "temp": TEMPERATURE})}
        ),
        "summer": fields(
            {
                **SEASON,
                "shade": fields(
                    {
                        "enabled": bool,
                        "start": TIME,
                        "end": TIME,
                        "position": whole(0, 100),
                        "temp": TEMPERATURE,
                    }
                ),
            }
        ),
    }
)


def get_engine(hass: HomeAssistant) -> PresenceEngine | None:
    """Return the running engine."""
    entries = hass.config_entries.async_loaded_entries(DOMAIN)
    return entries[0].runtime_data.presence if entries else None


@callback
def async_register(hass: HomeAssistant) -> None:
    """Register the commands."""
    for command in (subscribe, settings, test, take_over):
        websocket_api.async_register_command(hass, command)


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/presence"})
@callback
def subscribe(hass: HomeAssistant, connection: Any, msg: dict[str, Any]) -> None:
    """Send the whole state now and after each change."""

    @callback
    def send() -> None:
        if (engine := get_engine(hass)) is not None:
            connection.send_event(msg["id"], engine.snapshot())

    connection.subscriptions[msg["id"]] = async_dispatcher_connect(
        hass, SIGNAL_UPDATE, send
    )
    connection.send_result(msg["id"])
    send()


@websocket_api.websocket_command(
    {vol.Required("type"): f"{DOMAIN}/presence_settings", vol.Required("changes"): CHANGES}
)
@websocket_api.require_admin
@callback
def settings(hass: HomeAssistant, connection: Any, msg: dict[str, Any]) -> None:
    """Change some settings."""
    if (engine := get_engine(hass)) is None:
        connection.send_error(msg["id"], "not_loaded", "Sécurité maison est arrêté")
        return
    try:
        engine.update_settings(msg["changes"])
    except HomeAssistantError as err:
        connection.send_error(msg["id"], "failed", str(err))
        return
    connection.send_result(msg["id"])


@websocket_api.websocket_command(
    {vol.Required("type"): f"{DOMAIN}/presence_test", vol.Required("entity_id"): DEVICE}
)
@websocket_api.require_admin
@websocket_api.async_response
async def test(hass: HomeAssistant, connection: Any, msg: dict[str, Any]) -> None:
    """Turn a device on for a few seconds."""
    if (engine := get_engine(hass)) is None:
        connection.send_error(msg["id"], "not_loaded", "Sécurité maison est arrêté")
        return
    try:
        answered = await engine.async_test(msg["entity_id"])
    except HomeAssistantError as err:
        connection.send_error(msg["id"], "failed", str(err))
        return
    connection.send_result(msg["id"], {"answered": answered})


@websocket_api.websocket_command(
    {vol.Required("type"): f"{DOMAIN}/presence_take_over"}
)
@websocket_api.require_admin
@websocket_api.async_response
async def take_over(hass: HomeAssistant, connection: Any, msg: dict[str, Any]) -> None:
    """Stop the old integration and continue here with its settings."""
    if (engine := get_engine(hass)) is None:
        connection.send_error(msg["id"], "not_loaded", "Sécurité maison est arrêté")
        return
    try:
        await engine.async_take_over()
    except HomeAssistantError as err:
        connection.send_error(msg["id"], "failed", str(err))
        return
    connection.send_result(msg["id"])
