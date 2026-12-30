"""Buttons, pictures, flat batteries and lights of the cameras."""

import asyncio
from datetime import timedelta

from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util
import pytest
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
)

ALARM = "alarm_control_panel.a"
PERSON = "binary_sensor.entree_person"
SPOT = "switch.projecteur"


def set_alarm(hass, state):
    hass.states.async_set(ALARM, state, {"supported_features": 7})


async def settle(hass):
    for _ in range(8):
        await asyncio.sleep(0)
    await hass.async_block_till_done()
    for _ in range(8):
        await asyncio.sleep(0)


async def later(hass, freezer, seconds):
    freezer.tick(timedelta(seconds=seconds))
    async_fire_time_changed(hass, dt_util.utcnow())
    await settle(hass)


def press(hass, message, title):
    action = next(a for a in message["data"]["actions"] if a["title"] == title)
    hass.bus.async_fire("mobile_app_notification_action", {"action": action["action"]})


@pytest.fixture
def switched(hass, house):
    """Lights that obey, and what was asked."""
    done = []

    def add(service, state):
        async def handle(call):
            ids = call.data["entity_id"]
            for entity_id in [ids] if isinstance(ids, str) else ids:
                done.append((service, entity_id))
                hass.states.async_set(entity_id, state)

        hass.services.async_register("homeassistant", service, handle)

    add("turn_on", "on")
    add("turn_off", "off")
    hass.states.async_set(SPOT, "off")
    hass.states.async_set("sun.sun", "below_horizon")
    return done


async def test_intrusion_buttons_and_pictures(hass, house):
    disarmed = []

    async def disarm(call):
        disarmed.append(call)
        set_alarm(hass, "disarmed")

    hass.services.async_register("alarm_control_panel", "alarm_disarm", disarm)
    house.engine.update_routine("siren", {"enabled": True})
    set_alarm(hass, "armed_away")
    await settle(hass)
    house.engine.pause(None)
    set_alarm(hass, "triggered")
    await settle(hass)
    sent = [c.data for c in house.calls["Apple"]]
    assert "critical" in sent[0]["data"]["push"]["sound"]
    assert "image" not in sent[0]["data"]
    # One picture for each camera, which does not ring again.
    assert {c["title"] for c in sent[1:]} == {"Entrée", "Jardin"}
    assert all(c["data"]["image"] and "push" not in c["data"] for c in sent[1:])
    assert [a["title"] for a in sent[0]["data"]["actions"]] == [
        "Voir les caméras",
        "Couper la sirène",
        "Fausse alerte",
    ]
    assert all(a["authenticationRequired"] for a in sent[0]["data"]["actions"][1:])

    press(hass, sent[1], "Couper la sirène")
    await settle(hass)
    assert not house.engine.routines.ringing and not disarmed
    press(hass, sent[0], "Fausse alerte")
    await settle(hass)
    assert len(disarmed) == 1

    # The same notification can never disarm the alarm later.
    set_alarm(hass, "armed_away")
    await settle(hass)
    press(hass, sent[0], "Fausse alerte")
    await settle(hass)
    assert len(disarmed) == 1
    assert "terminée" in house.calls["Apple"][-1].data["message"]


async def test_the_alert_leads_to_the_right_camera(hass, house):
    house.engine.update_routine("siren", {"enabled": True, "photos": False})
    set_alarm(hass, "armed_away")
    await house.detect("binary_sensor.jardin_person")
    set_alarm(hass, "triggered")
    await settle(hass)
    action = house.calls["Apple"][-1].data["data"]["actions"][0]
    assert action["title"] == "Voir la caméra"
    assert action["uri"].endswith("camera.jardin_main")


async def test_try_the_notification(hass, house):
    house.engine.routines.test_alert()
    await settle(hass)
    sent = [c.data for c in house.calls["Apple"]]
    assert len(sent) == 3 and not house.engine.routines.ringing
    set_alarm(hass, "armed_away")
    press(hass, sent[0], "Fausse alerte")
    await settle(hass)
    assert "Essai réussi" in house.calls["Apple"][-1].data["message"]
    assert hass.states.get(ALARM).state == "armed_away"


async def test_flat_battery_and_lost_device(hass, house, freezer):
    source = MockConfigEntry(domain="zha")
    source.add_to_hass(hass)
    device = dr.async_get(hass).async_get_or_create(
        config_entry_id=source.entry_id, identifiers={("zha", "1")}, name="Fumée salon"
    )
    registry = er.async_get(hass)
    ids = [
        registry.async_get_or_create(
            domain, "zha", kind, device_id=device.id, original_device_class=kind,
            suggested_object_id=kind,
        ).entity_id
        for domain, kind in (("binary_sensor", "smoke"), ("sensor", "battery"))
    ]
    hass.states.async_set(ids[0], "off")
    hass.states.async_set(ids[1], "80")
    watch, sent = house.engine.watch, house.calls["Apple"]
    await watch.async_check()
    assert not sent
    hass.states.async_set(ids[1], "15")
    await watch.async_check()
    await watch.async_check()
    assert [c.data["message"] for c in sent] == ["Pile faible : Fumée salon (15 %)"]

    # A short silence is normal; a long one is told once, even after a restart.
    for entity_id in ids:
        hass.states.async_set(entity_id, "unavailable")
    await watch.async_check()
    assert len(sent) == 1
    freezer.tick(timedelta(minutes=31))
    await watch.async_check()
    assert sent[-1].data["message"] == "Ne répond plus : Fumée salon"
    assert await hass.config_entries.async_reload(house.entry.entry_id)
    watch = house.entry.runtime_data.watch
    await watch.async_check()
    assert len(sent) == 2
    hass.states.async_set(ids[0], "off")
    hass.states.async_set(ids[1], "15")
    await watch.async_check()
    assert "Répond de nouveau" in sent[-1].data["message"] and len(sent) == 3

    # A camera counts as one device.
    lines = {d["name"]: d for d in watch.devices()}
    assert set(lines) == {"Fumée salon", "Entrée", "Jardin"}
    house.entry.runtime_data.update_routine("watch", {"ignored": [device.id]})
    assert not {d["name"]: d for d in watch.devices()}["Fumée salon"]["watched"]


async def test_lights_of_a_camera(hass, house, freezer, switched):
    engine = house.engine
    camera = next(c["id"] for c in engine.snapshot()["cameras"] if c["name"] == "Entrée")
    engine.update_lighting(camera, {"enabled": True, "lights": [SPOT]})
    engine.pause(None)

    async def seen(state="on"):
        hass.states.async_set(PERSON, state)
        await settle(hass)

    await seen()
    assert switched == [("turn_on", SPOT)]
    # Still there after five minutes: the light stays on.
    await later(hass, freezer, 301)
    assert len(switched) == 1
    await seen("off")
    await later(hass, freezer, 301)
    assert switched[1:] == [("turn_off", SPOT)]

    # Turned on by hand: never turned off.
    hass.states.async_set(SPOT, "on")
    await seen()
    await seen("off")
    await later(hass, freezer, 301)
    assert len(switched) == 2

    # Not during the day.
    hass.states.async_set(SPOT, "off")
    hass.states.async_set("sun.sun", "above_horizon")
    await seen()
    await seen("off")
    assert len(switched) == 2


async def test_lights_leave_the_alarm_alone(hass, house, freezer, switched):
    engine = house.engine
    camera = next(c["id"] for c in engine.snapshot()["cameras"] if c["name"] == "Entrée")
    engine.update_lighting(camera, {"enabled": True, "lights": [SPOT]})
    engine.update_routine("siren", {"enabled": True, "turn_on": [SPOT], "photos": False})
    set_alarm(hass, "armed_away")
    hass.states.async_set(PERSON, "on")
    await settle(hass)
    hass.states.async_set(PERSON, "off")
    set_alarm(hass, "triggered")
    await settle(hass)
    switched.clear()
    await later(hass, freezer, 301)
    assert switched == []

    # The arrival keeps the light that the camera turned on.
    set_alarm(hass, "disarmed")
    hass.states.async_set(SPOT, "off")
    await settle(hass)
    switched.clear()
    hass.states.async_set(PERSON, "on")
    await settle(hass)
    hass.states.async_set(PERSON, "off")
    engine.update_routine("arrival", {"turn_on": [SPOT]})
    engine.routines._arrival_lights()
    await later(hass, freezer, 301)
    assert ("turn_off", SPOT) not in switched


async def test_light_goes_off_after_a_restart(hass, house, freezer, switched):
    camera = next(c["id"] for c in house.engine.snapshot()["cameras"] if c["name"] == "Entrée")
    house.engine.update_lighting(camera, {"enabled": True, "lights": [SPOT]})
    hass.states.async_set(PERSON, "on")
    await settle(hass)
    hass.states.async_set(PERSON, "off")
    assert await hass.config_entries.async_reload(house.entry.entry_id)
    await later(hass, freezer, 301)
    assert switched == [("turn_on", SPOT), ("turn_off", SPOT)]
