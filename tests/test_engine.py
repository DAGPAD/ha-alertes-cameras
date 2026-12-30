"""From a detection to the phones."""

from datetime import timedelta

from homeassistant.data_entry_flow import FlowResultType
from homeassistant.exceptions import HomeAssistantError
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import async_fire_time_changed

ALARM = "alarm_control_panel.a"
PERSON = "binary_sensor.entree_person"


def arm(hass, state, **attributes):
    hass.states.async_set(ALARM, state, {"supported_features": 7, **attributes})


def rule_id(house, camera="Entrée", kind="person"):
    for item in house.engine.snapshot()["cameras"]:
        if item["name"] == camera:
            return next(d["id"] for d in item["detections"] if d["kind"] == kind)


async def test_level_follows_alarm(hass, house):
    await house.detect()
    assert not house.calls["Apple"]

    arm(hass, "armed_home")
    await house.detect()
    data = house.calls["Google"][0].data
    assert data["title"] == "Entrée"
    assert data["message"].startswith("Personne détectée à ")
    assert data["data"]["channel"] == "Caméras"
    assert "push" not in house.calls["Apple"][0].data["data"]

    # Stronger: goes through although the delay is not over.
    arm(hass, "armed_away")
    await house.detect()
    assert house.calls["Google"][1].data["data"]["channel"] == "alarm_stream"
    assert house.calls["Apple"][1].data["data"]["push"]["sound"]["critical"] == 1
    # Same level inside the delay.
    await house.detect()
    assert len(house.calls["Google"]) == 2


async def test_transitions(hass, house):
    engine = house.engine
    arm(hass, "arming")
    assert engine.mode == "disarmed"
    arm(hass, "armed_night")
    await hass.async_block_till_done()
    for state in ("pending", "triggered", "unavailable"):
        arm(hass, state)
        assert engine.mode == "armed_night"
    arm(hass, "triggered", arm_mode="armed_home")
    assert engine.mode == "armed_home"
    hass.states.async_remove(ALARM)
    assert engine.mode == "armed_night"
    engine.update_settings({"alarm": None})
    assert engine.modes == ["always"]
    await house.detect()
    assert len(house.calls["Google"]) == 1


async def test_startup_and_reconnection(hass, house):
    arm(hass, "armed_away")
    hass.states.async_remove(PERSON)
    hass.states.async_set(PERSON, "on")
    await hass.async_block_till_done()
    assert not house.calls["Google"]
    hass.states.async_set(PERSON, "unavailable")
    hass.states.async_set(PERSON, "on")
    await hass.async_block_till_done()
    assert len(house.calls["Google"]) == 1


async def test_pause(hass, house, freezer):
    arm(hass, "armed_away")
    hass.bus.async_fire(
        "mobile_app_notification_action", {"action": "ALERTES_CAMERAS_PAUSE_1H"}
    )
    await hass.async_block_till_done()
    assert hass.states.get("switch.alertes_cameras_alerts_active").state == "off"
    await house.detect()
    assert not house.calls["Google"]
    freezer.tick(timedelta(minutes=61))
    async_fire_time_changed(hass, dt_util.utcnow())
    await hass.async_block_till_done()
    assert hass.states.get("switch.alertes_cameras_alerts_active").state == "on"
    await house.detect()
    assert len(house.calls["Google"]) == 1


async def test_photo(hass, house, hass_client_no_auth):
    arm(hass, "armed_away")
    await house.detect()
    assert house.picture.call_args.args[1] == "camera.entree_main"
    url = house.calls["Apple"][0].data["data"]["image"]
    client = await hass_client_no_auth()
    response = await client.get(url)
    assert response.status == 200 and await response.read() == b"photo"
    assert (await client.get(url.split("?")[0])).status == 401

    # A camera that does not answer never blocks the alert.
    house.picture.side_effect = HomeAssistantError("no answer")
    await house.detect("binary_sensor.jardin_person")
    assert "image" not in house.calls["Apple"][1].data["data"]


async def test_failed_phone_is_shown(hass, house):
    arm(hass, "armed_away")
    hass.services.async_remove("notify", "mobile_app_pixel")
    await house.detect()
    assert len(house.calls["Apple"]) == 1
    item = house.engine.snapshot()["history"][0]
    assert item["sent"] == 1 and item["errors"][0].startswith("Pixel")


async def test_page_and_reload(hass, house, hass_ws_client):
    client = await hass_ws_client(hass)

    async def ask(command, **values):
        await client.send_json_auto_id({"type": f"alertes_cameras/{command}", **values})
        while (msg := await client.receive_json())["type"] == "event":
            pass
        return msg

    assert (await ask("subscribe"))["success"]
    data = (await client.receive_json())["event"]
    assert [c["name"] for c in data["cameras"]] == ["Entrée", "Jardin"]
    assert len(data["cameras"][0]["detections"]) == 2
    assert data["modes"] == ["disarmed", "armed_home", "armed_away", "armed_night"]

    person = rule_id(house)
    changes = {"levels": {"disarmed": "silent"}, "schedule": {"start": "21:30"}}
    assert (await ask("rule", detection=person, changes=changes))["success"]
    assert not (await ask("rule", detection=person, changes={"levels": {"x": "off"}}))["success"]
    assert not (await ask("rule", detection="gone", changes={}))["success"]
    camera = data["cameras"][0]["id"]
    assert (await ask("copy", camera=camera))["success"]
    assert (await ask("camera", camera=camera, changes={"enabled": False}))["success"]
    assert (await ask("test", level="critical"))["result"] == {"sent": 2, "errors": []}

    assert await hass.config_entries.async_reload(house.entry.entry_id)
    await hass.async_block_till_done()
    house.engine = house.entry.runtime_data
    first, second = house.engine.snapshot()["cameras"]
    assert not first["enabled"] and second["enabled"]
    rule = next(d for d in second["detections"] if d["kind"] == "person")
    assert rule["levels"]["disarmed"] == "silent"
    assert rule["levels"]["armed_away"] == "critical"
    assert rule["schedule"]["start"] == "21:30"


async def test_only_admin_can_change(hass, house, hass_ws_client, hass_read_only_access_token):
    client = await hass_ws_client(hass, hass_read_only_access_token)
    await client.send_json_auto_id({"type": "alertes_cameras/pause", "minutes": None})
    assert (await client.receive_json())["error"]["code"] == "unauthorized"


async def test_flow(hass, house):
    """A second copy cannot be added."""
    result = await hass.config_entries.flow.async_init(
        "alertes_cameras", context={"source": "user"}
    )
    assert result["type"] is FlowResultType.ABORT


async def test_camera_button(hass, house):
    """Works while disarmed and paused, and tells when there is no picture."""
    house.engine.pause(None)
    camera = house.engine.snapshot()["cameras"][0]["id"]
    assert await house.engine.test_camera(camera) == {
        "sent": 2,
        "errors": [],
        "photo": True,
    }
    data = house.calls["Google"][0].data
    assert data["title"] == "Entrée" and "image" in data["data"]
    house.picture.side_effect = HomeAssistantError("no answer")
    result = await house.engine.test_camera(camera)
    assert result["sent"] == 2 and not result["photo"]
    assert not house.engine.history
