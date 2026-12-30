"""What the settings page can ask."""

from __future__ import annotations

from typing import Any

import voluptuous as vol
from aiohttp import web
from homeassistant.components import websocket_api
from homeassistant.components.http import HomeAssistantView
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.dispatcher import async_dispatcher_connect

from .const import ALWAYS, DOMAIN, LEVELS, MODES, SIGNAL_UPDATE
from .engine import AlertEngine


def entities(*domains: str) -> Any:
    """Accept a list of entities of these types."""
    return [vol.Match(rf"^({'|'.join(domains)})\.\w+$")]


DAYS = [vol.All(int, vol.Range(0, 6))]
DEVICES = entities(
    "light", "switch", "remote", "media_player", "fan", "siren", "scene", "script",
    "input_boolean",
)
NOTIFY = {vol.Optional("notify"): vol.In(LEVELS), vol.Optional("enabled"): bool}
TIME = vol.Match(r"^([01]\d|2[0-3]):[0-5]\d$")


ROUTINES = {
    "common": vol.Schema(
        {
            vol.Optional("people"): entities("person", "device_tracker"),
            vol.Optional("code"): vol.Any(None, vol.All(str, vol.Length(1, 64))),
        }
    ),
    "departure": vol.Schema(
        {
            **NOTIFY,
            vol.Optional("delay"): vol.All(int, vol.Range(0, 60)),
            vol.Optional("turn_off"): entities(
                "light", "switch", "media_player", "fan", "remote", "input_boolean"
            ),
        }
    ),
    "arrival": vol.Schema(
        {
            **NOTIFY,
            vol.Optional("covers"): {
                vol.Match(r"^cover\.\w+$"): vol.All(int, vol.Range(0, 100))
            },
            vol.Optional("covers_when"): vol.In(["always", "day", "hours"]),
            vol.Optional("turn_on"): DEVICES,
            vol.Optional("start"): TIME,
            vol.Optional("end"): TIME,
        }
    ),
    "night": vol.Schema(
        {
            **NOTIFY,
            vol.Optional("time"): TIME,
            vol.Optional("days"): DAYS,
            vol.Optional("mode"): vol.In([m for m in MODES if m != "disarmed"]),
            vol.Optional("sensors"): entities("binary_sensor"),
            vol.Optional("wait"): bool,
            vol.Optional("covers"): entities("cover"),
            vol.Optional("covers_away"): bool,
        }
    ),
    "morning": vol.Schema(
        {
            **NOTIFY,
            vol.Optional("start"): TIME,
            vol.Optional("end"): TIME,
            vol.Optional("days"): DAYS,
            vol.Optional("sensors"): entities("binary_sensor"),
            vol.Optional("covers"): entities("cover"),
            vol.Optional("position"): vol.All(int, vol.Range(1, 100)),
            vol.Optional("turn_on"): DEVICES,
            vol.Optional("player"): vol.Any(None, vol.Match(r"^media_player\.\w+$")),
            vol.Optional("media"): vol.Any(
                None, {vol.Required(k): str for k in ("id", "type", "title")}
            ),
            vol.Optional("delay"): vol.All(int, vol.Range(0, 300)),
        }
    ),
    "siren": vol.Schema(
        {
            **NOTIFY,
            vol.Optional("turn_on"): DEVICES,
            vol.Optional("blink"): entities("light", "switch"),
            vol.Optional("buttons"): entities("button", "input_button"),
            vol.Optional("presses"): vol.All(int, vol.Range(1, 20)),
            vol.Optional("turn_off"): bool,
            vol.Optional("photos"): bool,
        }
    ),
    "watch": vol.Schema(
        {
            **NOTIFY,
            vol.Optional("battery"): vol.All(int, vol.Range(1, 90)),
            vol.Optional("delay"): vol.All(int, vol.Range(5, 1440)),
            vol.Optional("ignored"): [str],
        }
    ),
    "smoke": vol.Schema(
        {
            **NOTIFY,
            vol.Optional("sensors"): entities("binary_sensor"),
            vol.Optional("turn_on"): DEVICES,
            vol.Optional("blink"): entities("light", "switch"),
            vol.Optional("buttons"): entities("button", "input_button"),
            vol.Optional("presses"): vol.All(int, vol.Range(1, 20)),
            vol.Optional("covers"): entities("cover"),
            vol.Optional("turn_off"): bool,
        }
    ),
}


def get_engine(hass: HomeAssistant) -> AlertEngine | None:
    """Return the running engine."""
    entries = hass.config_entries.async_loaded_entries(DOMAIN)
    return entries[0].runtime_data if entries else None


@callback
def async_register(hass: HomeAssistant) -> None:
    """Register the commands and the pictures."""
    for command in (subscribe, settings, camera, rule, copy, lighting, test_lighting, pause, test, test_camera, routine, test_routine, stop_signal):
        websocket_api.async_register_command(hass, command)
    hass.http.register_view(ImageView)


class ImageView(HomeAssistantView):
    """Serve the picture of an alert to signed-in users and signed links."""

    url = f"/api/{DOMAIN}/image/{{alert_id}}.jpg"
    name = f"api:{DOMAIN}:image"

    async def get(self, request: web.Request, alert_id: str) -> web.Response:
        """Return the picture."""
        engine = get_engine(request.app["hass"])
        if engine is None or alert_id not in engine.images:
            return web.Response(status=404)
        content_type, content = engine.images[alert_id]
        return web.Response(body=content, content_type=content_type)


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/subscribe"})
@callback
def subscribe(hass: HomeAssistant, connection: Any, msg: dict[str, Any]) -> None:
    """Send the whole state now and after each change."""

    @callback
    def send() -> None:
        engine = get_engine(hass)
        if engine is not None:
            connection.send_event(msg["id"], engine.snapshot())

    connection.subscriptions[msg["id"]] = async_dispatcher_connect(
        hass, SIGNAL_UPDATE, send
    )
    connection.send_result(msg["id"])
    send()


def _run(hass: HomeAssistant, connection: Any, msg: dict[str, Any], method: str, *args: Any) -> None:
    """Apply a change and answer."""
    if (engine := get_engine(hass)) is None:
        connection.send_error(msg["id"], "not_loaded", "Sécurité maison est arrêté")
        return
    try:
        getattr(engine, method)(*args)
    except HomeAssistantError as err:
        connection.send_error(msg["id"], "failed", str(err))
        return
    connection.send_result(msg["id"])


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/settings",
        vol.Required("changes"): {
            vol.Optional("alarm"): vol.Any(None, vol.Match(r"^alarm_control_panel\.\w+$")),
            vol.Optional("phones"): [str],
        },
    }
)
@websocket_api.require_admin
@callback
def settings(hass: HomeAssistant, connection: Any, msg: dict[str, Any]) -> None:
    """Change the alarm or the phones."""
    _run(hass, connection, msg, "update_settings", msg["changes"])


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/camera",
        vol.Required("camera"): str,
        vol.Required("changes"): {
            vol.Optional("enabled"): bool,
            vol.Optional("photo"): bool,
            vol.Optional("photo_entity"): vol.Match(r"^camera\.\w+$"),
        },
    }
)
@websocket_api.require_admin
@callback
def camera(hass: HomeAssistant, connection: Any, msg: dict[str, Any]) -> None:
    """Change a camera."""
    _run(hass, connection, msg, "update_camera", msg["camera"], msg["changes"])


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/rule",
        vol.Required("detection"): str,
        vol.Required("changes"): {
            vol.Optional("levels"): {vol.In([*MODES, ALWAYS]): vol.In(LEVELS)},
            vol.Optional("schedule"): {
                vol.Optional("enabled"): bool,
                vol.Optional("start"): TIME,
                vol.Optional("end"): TIME,
                vol.Optional("days"): [vol.All(int, vol.Range(0, 6))],
            },
            vol.Optional("cooldown"): vol.All(int, vol.Range(0, 1440)),
        },
    }
)
@websocket_api.require_admin
@callback
def rule(hass: HomeAssistant, connection: Any, msg: dict[str, Any]) -> None:
    """Change a detection."""
    _run(hass, connection, msg, "update_rule", msg["detection"], msg["changes"])


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/lighting",
        vol.Required("camera"): str,
        vol.Required("changes"): {
            vol.Optional("enabled"): bool,
            vol.Optional("lights"): entities("light", "switch", "input_boolean"),
            vol.Optional("kinds"): [str],
            vol.Optional("minutes"): vol.All(int, vol.Range(1, 240)),
            vol.Optional("when"): vol.In(["night", "hours", "always"]),
            vol.Optional("start"): TIME,
            vol.Optional("end"): TIME,
        },
    }
)
@websocket_api.require_admin
@callback
def lighting(hass: HomeAssistant, connection: Any, msg: dict[str, Any]) -> None:
    """Change the lights of a camera."""
    _run(hass, connection, msg, "update_lighting", msg["camera"], msg["changes"])


@websocket_api.websocket_command(
    {vol.Required("type"): f"{DOMAIN}/test_lighting", vol.Required("camera"): str}
)
@websocket_api.require_admin
@callback
def test_lighting(hass: HomeAssistant, connection: Any, msg: dict[str, Any]) -> None:
    """Try the lights of a camera."""
    _run(hass, connection, msg, "test_lighting", msg["camera"])


@websocket_api.websocket_command(
    {vol.Required("type"): f"{DOMAIN}/copy", vol.Required("camera"): str}
)
@websocket_api.require_admin
@callback
def copy(hass: HomeAssistant, connection: Any, msg: dict[str, Any]) -> None:
    """Copy the detections of a camera to the others."""
    _run(hass, connection, msg, "copy_camera", msg["camera"])


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/pause",
        vol.Required("minutes"): vol.Any(None, vol.All(int, vol.Range(0, 10080))),
    }
)
@websocket_api.require_admin
@callback
def pause(hass: HomeAssistant, connection: Any, msg: dict[str, Any]) -> None:
    """Pause or resume the alerts."""
    _run(hass, connection, msg, "pause", msg["minutes"])


@websocket_api.websocket_command(
    {vol.Required("type"): f"{DOMAIN}/test", vol.Required("level"): vol.In(LEVELS[1:])}
)
@websocket_api.require_admin
@websocket_api.async_response
async def test(hass: HomeAssistant, connection: Any, msg: dict[str, Any]) -> None:
    """Send a test notification."""
    if (engine := get_engine(hass)) is None:
        connection.send_error(msg["id"], "not_loaded", "Sécurité maison est arrêté")
        return
    sent, errors = await engine.notify(
        msg["level"], "Sécurité maison", "Ceci est un essai", tag=f"{DOMAIN}_test"
    )
    connection.send_result(msg["id"], {"sent": sent, "errors": errors})


@websocket_api.websocket_command(
    {vol.Required("type"): f"{DOMAIN}/test_camera", vol.Required("camera"): str}
)
@websocket_api.require_admin
@websocket_api.async_response
async def test_camera(hass: HomeAssistant, connection: Any, msg: dict[str, Any]) -> None:
    """Send a test notification with a picture of the camera."""
    if (engine := get_engine(hass)) is None:
        connection.send_error(msg["id"], "not_loaded", "Sécurité maison est arrêté")
        return
    try:
        result = await engine.test_camera(msg["camera"])
    except HomeAssistantError as err:
        connection.send_error(msg["id"], "failed", str(err))
        return
    connection.send_result(msg["id"], result)


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/routine",
        vol.Required("block"): vol.In(list(ROUTINES)),
        vol.Required("changes"): dict,
    }
)
@websocket_api.require_admin
@callback
def routine(hass: HomeAssistant, connection: Any, msg: dict[str, Any]) -> None:
    """Change what the alarm does by itself."""
    try:
        changes = ROUTINES[msg["block"]](msg["changes"])
    except vol.Invalid as err:
        connection.send_error(msg["id"], "invalid_format", str(err))
        return
    _run(hass, connection, msg, "update_routine", msg["block"], changes)


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/test_routine",
        vol.Required("block"): vol.In(["departure", "arrival", "morning", "siren", "smoke", "alert"]),
    }
)
@websocket_api.require_admin
@websocket_api.async_response
async def test_routine(hass: HomeAssistant, connection: Any, msg: dict[str, Any]) -> None:
    """Try the actions of a block."""
    if (engine := get_engine(hass)) is None:
        connection.send_error(msg["id"], "not_loaded", "Sécurité maison est arrêté")
        return
    if msg["block"] == "alert":
        engine.routines.test_alert()
    else:
        await engine.routines.test(msg["block"])
    connection.send_result(msg["id"])


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/stop",
        vol.Required("block"): vol.In(["siren", "smoke"]),
    }
)
@websocket_api.require_admin
@callback
def stop_signal(hass: HomeAssistant, connection: Any, msg: dict[str, Any]) -> None:
    """Stop the noise and the lights."""
    if engine := get_engine(hass):
        engine.routines.stop_signal(msg["block"])
    connection.send_result(msg["id"])
