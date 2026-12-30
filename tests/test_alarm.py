"""What the alarm does by itself."""

import asyncio
from datetime import timedelta

from homeassistant.util import dt as dt_util
import pytest
from pytest_homeassistant_custom_component.common import (
    async_fire_time_changed,
    async_mock_service,
)

ALARM = "alarm_control_panel.a"
ME = "device_tracker.me"
OTHER = "person.other"
LAMP, BLINK = "light.lamp", "switch.blink"


def set_alarm(hass, state, **attributes):
    hass.states.async_set(ALARM, state, {"supported_features": 7, **attributes})


@pytest.fixture
def calls(hass, house):
    """Record the calls; the fake alarm obeys."""
    found = []

    def handler(service, state):
        async def handle(call):
            found.append((service, dict(call.data)))
            if state:
                set_alarm(hass, state)

        hass.services.async_register("alarm_control_panel", service, handle)

    handler("alarm_arm_away", "armed_away")
    handler("alarm_arm_home", "armed_home")
    handler("alarm_disarm", "disarmed")
    return found


def names(calls):
    return [name for name, _ in calls]


async def wait(hass, freezer, seconds):
    freezer.tick(timedelta(seconds=seconds))
    async_fire_time_changed(hass, dt_util.utcnow())
    await hass.async_block_till_done(wait_background_tasks=True)


async def settle(hass):
    for _ in range(5):
        await asyncio.sleep(0)
    await hass.async_block_till_done()


async def test_everything_is_off_at_first(hass, house, calls):
    house.engine.update_routine("common", {"people": [ME]})
    hass.states.async_set(ME, "home")
    hass.states.async_set(ME, "not_home")
    set_alarm(hass, "triggered")
    await hass.async_block_till_done(wait_background_tasks=True)
    assert not calls and not house.calls["Google"]


async def test_departure_and_arrival(hass, house, calls, freezer):
    engine = house.engine
    hass.states.async_set(ME, "home", {"friendly_name": "Moi"})
    hass.states.async_set(OTHER, "home")
    engine.update_routine("common", {"people": [ME, OTHER], "code": "9876"})
    engine.update_routine("departure", {"enabled": True, "delay": 2})
    engine.update_routine("arrival", {"enabled": True})

    # Someone is still there.
    hass.states.async_set(ME, "not_home")
    await wait(hass, freezer, 180)
    assert not calls
    # An unknown place does not count as a departure.
    hass.states.async_set(OTHER, "unavailable")
    await wait(hass, freezer, 180)
    assert not calls
    # Comes back during the delay.
    hass.states.async_set(OTHER, "not_home")
    await wait(hass, freezer, 60)
    hass.states.async_set(OTHER, "home")
    await wait(hass, freezer, 180)
    assert not calls
    hass.states.async_set(OTHER, "Travail")
    await wait(hass, freezer, 121)
    assert names(calls) == ["alarm_arm_away"] and calls[0][1]["code"] == "9876"
    # Back through a moment without network.
    hass.states.async_set(ME, "unknown")
    await hass.async_block_till_done(wait_background_tasks=True)
    assert names(calls) == ["alarm_arm_away"]
    hass.states.async_set(ME, "home", {"friendly_name": "Moi"})
    await hass.async_block_till_done(wait_background_tasks=True)
    assert names(calls) == ["alarm_arm_away", "alarm_disarm"]
    assert engine.history[0]["message"] == "Désactivation : Moi est de retour"
    assert "9876" not in str(engine.snapshot())


async def test_open_door_is_reported(hass, house, calls):
    hass.states.async_set(ME, "home")
    hass.states.async_set("binary_sensor.door", "on", {"friendly_name": "Porte"})
    house.engine.update_routine("common", {"people": [ME]})
    house.engine.update_routine("departure", {"enabled": True, "delay": 0})
    hass.states.async_set(ME, "not_home")
    await hass.async_block_till_done(wait_background_tasks=True)
    hass.bus.async_fire("alarmo_failed_to_arm", {"sensors": ["binary_sensor.door"]})
    await hass.async_block_till_done(wait_background_tasks=True)
    data = house.calls["Google"][-1].data
    assert data["message"] == "L'alarme n'a pas pu s'activer. Ouvert : Porte"
    assert data["data"]["channel"] == "alarm_stream"


async def test_refused_disarm_is_reported(hass, house, calls, freezer):
    async def refuse(call):
        raise ValueError("code")

    hass.services.async_register("alarm_control_panel", "alarm_disarm", refuse)
    hass.states.async_set(ME, "not_home")
    set_alarm(hass, "armed_away")
    house.engine.update_routine("common", {"people": [ME]})
    house.engine.update_routine("arrival", {"enabled": True})
    hass.states.async_set(ME, "home")
    await hass.async_block_till_done(wait_background_tasks=True)
    await wait(hass, freezer, 11)
    assert "n'a pas pu se désactiver" in house.engine.history[0]["message"]


async def test_night(hass, house, calls, freezer):
    freezer.move_to("2026-12-30 21:59:00+00:00")
    await hass.config.async_set_time_zone("Europe/Paris")
    covers = async_mock_service(hass, "cover", "close_cover")
    room = "binary_sensor.room"
    hass.states.async_set(room, "on")
    engine = house.engine
    night = {"enabled": True, "time": "23:00", "sensors": [room], "covers": ["cover.a"]}
    engine.update_routine("night", night)
    await wait(hass, freezer, 60)
    assert not calls and not covers
    assert "occupée" in engine.history[0]["message"]

    # The next day, wait for the room to be quiet.
    engine.update_routine("night", {"wait": True})
    freezer.move_to("2026-12-31 21:59:30+00:00")
    await wait(hass, freezer, 30)
    hass.states.async_set(room, "off")
    await wait(hass, freezer, 60)
    assert not calls
    await wait(hass, freezer, 300)
    assert names(calls) == ["alarm_arm_home"] and len(covers) == 1

    # An empty house stays in away mode.
    set_alarm(hass, "armed_away")
    freezer.move_to("2027-01-01 21:59:30+00:00")
    await wait(hass, freezer, 30)
    assert len(calls) == 1 and len(covers) == 1


async def test_morning(hass, house, calls, freezer):
    freezer.move_to("2026-12-30 06:00:00+00:00")
    await hass.config.async_set_time_zone("Europe/Paris")
    on = async_mock_service(hass, "homeassistant", "turn_on")
    position = async_mock_service(hass, "cover", "set_cover_position")
    radio = async_mock_service(hass, "media_player", "play_media")
    hass.states.async_set("cover.a", "closed", {"supported_features": 15})
    motion = "binary_sensor.hall"
    hass.states.async_set(motion, "off")
    house.engine.update_routine(
        "morning",
        {
            "enabled": True,
            "sensors": [motion],
            "covers": ["cover.a"],
            "position": 80,
            "turn_on": [LAMP],
            "player": "media_player.a",
            "media": {"id": "x", "type": "audio/aac", "title": "Radio"},
            "delay": 0,
        },
    )

    async def move():
        hass.states.async_set(motion, "off")
        hass.states.async_set(motion, "on")
        await wait(hass, freezer, 2)

    # Movement never disarms an empty house.
    set_alarm(hass, "armed_away")
    await move()
    assert not calls
    set_alarm(hass, "armed_home")
    await move()
    assert names(calls) == ["alarm_disarm"]
    assert position[0].data["position"] == 80
    assert len(on) == 1 and radio[0].data["media_content_id"] == "x"
    # Once a day.
    set_alarm(hass, "armed_home")
    await move()
    assert len(calls) == 1


async def test_siren(hass, house, calls):
    on = async_mock_service(hass, "homeassistant", "turn_on")
    off = async_mock_service(hass, "homeassistant", "turn_off")
    press = async_mock_service(hass, "button", "press")
    house.engine.update_routine(
        "siren",
        {
            "enabled": True,
            "turn_on": [LAMP, "siren.a", "siren.b"],
            "blink": [BLINK],
            "buttons": ["button.a"],
            "presses": 1,
        },
    )
    set_alarm(hass, "armed_away")
    set_alarm(hass, "triggered", open_sensors={"binary_sensor.door": "on"})
    await settle(hass)
    assert {c.data["entity_id"] for c in on} == {LAMP, "siren.a", "siren.b", BLINK}
    assert len(press) == 1
    assert "L'alarme sonne : binary_sensor.door" in [i["message"] for i in house.engine.history]
    assert house.engine.snapshot()["routines"]["ringing"] == ["siren"]
    set_alarm(hass, "unavailable")
    await settle(hass)
    assert house.engine.routines.ringing
    set_alarm(hass, "disarmed")
    await settle(hass)
    assert not house.engine.routines.ringing
    # The lamp stays on, the sirens do not.
    assert {c.data["entity_id"] for c in off} == {"siren.a", "siren.b", BLINK}


async def test_smoke_works_without_alarm(hass, house):
    engine = house.engine
    on = async_mock_service(hass, "homeassistant", "turn_on")
    off = async_mock_service(hass, "homeassistant", "turn_off")
    covers = async_mock_service(hass, "cover", "open_cover")
    kitchen, hall = "binary_sensor.kitchen_smoke", "binary_sensor.hall_smoke"
    hass.states.async_set(kitchen, "off", {"friendly_name": "Cuisine"})
    hass.states.async_set(hall, "off", {"friendly_name": "Couloir"})
    hass.states.async_set(LAMP, "off")
    engine.update_settings({"alarm": None})
    engine.pause(None)
    engine.update_routine(
        "smoke",
        {
            "enabled": True,
            "sensors": [kitchen, hall],
            "turn_on": [LAMP],
            "covers": ["cover.a"],
            "turn_off": True,
        },
    )
    hass.states.async_set(kitchen, "on", {"friendly_name": "Cuisine"})
    await settle(hass)
    assert house.calls["Google"][0].data["title"] == "🚨 Fumée"
    assert house.calls["Google"][0].data["message"] == "Fumée détectée : Cuisine"
    assert house.calls["Google"][0].data["data"]["channel"] == "alarm_stream"
    assert len(on) == 1 and len(covers) == 1
    # A second detector notifies again.
    hass.states.async_set(hall, "on", {"friendly_name": "Couloir"})
    await settle(hass)
    assert len(house.calls["Google"]) == 2
    # Stopped by hand: another setting does not start it again.
    engine.routines.stop_signal("smoke")
    engine.update_routine("smoke", {"presses": 3})
    await settle(hass)
    assert not engine.routines.ringing and len(house.calls["Google"]) == 2
    hass.states.async_set(hall, "off")
    # A burnt detector is still smoke; a clean one starts from zero.
    hass.states.async_set(kitchen, "unavailable")
    hass.states.async_set(kitchen, "on")
    await settle(hass)
    assert len(house.calls["Google"]) == 2
    hass.states.async_set(kitchen, "off")
    hass.states.async_set(kitchen, "on")
    await settle(hass)
    assert len(house.calls["Google"]) == 3 and engine.routines.ringing
    hass.states.async_set(kitchen, "off")
    await settle(hass)
    assert not engine.routines.ringing and off


async def test_trial_stops_alone(hass, house, freezer):
    async_mock_service(hass, "homeassistant", "turn_on")
    off = async_mock_service(hass, "homeassistant", "turn_off")
    hass.states.async_set(LAMP, "off")
    house.engine.update_routine("siren", {"turn_on": [LAMP]})
    await house.engine.routines.test("siren")
    await settle(hass)
    assert house.engine.routines.ringing
    freezer.tick(timedelta(seconds=11))
    async_fire_time_changed(hass, dt_util.utcnow())
    await settle(hass)
    assert not house.engine.routines.ringing
    assert off[-1].data["entity_id"] == LAMP


async def test_api_and_reload(hass, house, hass_ws_client):
    client = await hass_ws_client(hass)

    async def ask(block, changes):
        await client.send_json_auto_id(
            {"type": "alertes_cameras/routine", "block": block, "changes": changes}
        )
        return (await client.receive_json())["success"]

    lights = [f"light.l{i}" for i in range(30)]
    assert await ask("smoke", {"blink": lights})
    assert await ask("night", {"time": "22:30"})
    assert not await ask("night", {"time": "25:00"})
    assert not await ask("smoke", {"sensors": ["light.a"]})
    assert not await ask("siren", {"oops": 1})
    assert await hass.config_entries.async_reload(house.entry.entry_id)
    config = house.entry.runtime_data.routines.config
    assert config["smoke"]["blink"] == lights and config["night"]["time"] == "22:30"
    assert house.entry.runtime_data.phones


async def test_settings_of_version_1_are_kept(hass, house, hass_storage):
    engine = house.engine
    data = engine._data()
    del data["routines"]
    data["cameras"] = {"x": {"enabled": False}}
    await engine._store.async_save(data)
    await engine.async_load()
    assert engine.cameras == {"x": {"enabled": False}} and engine.phones
    assert not engine.routines.config["smoke"]["enabled"]


async def test_arrival_covers(hass, house, calls, freezer):
    position = async_mock_service(hass, "cover", "set_cover_position")
    opened = async_mock_service(hass, "cover", "open_cover")
    closed = async_mock_service(hass, "cover", "close_cover")
    for cover, features in (("a", 15), ("b", 3), ("c", 15)):
        hass.states.async_set(f"cover.{cover}", "open", {"supported_features": features})
    hass.states.async_set(ME, "home")
    hass.states.async_set(OTHER, "not_home")
    engine = house.engine
    engine.update_routine("common", {"people": [ME, OTHER]})
    covers = {"cover.a": 60, "cover.b": 100, "cover.c": 0}
    engine.update_routine("arrival", {"enabled": True, "covers": covers})

    async def trip(seconds, person=ME):
        hass.states.async_set(person, "not_home")
        await wait(hass, freezer, seconds)
        hass.states.async_set(person, "home")
        await hass.async_block_till_done(wait_background_tasks=True)

    # At night, only the alarm is handled.
    hass.states.async_set("sun.sun", "below_horizon")
    set_alarm(hass, "armed_away")
    await trip(600)
    assert names(calls) == ["alarm_disarm"] and not position
    # A location error does not move anything.
    hass.states.async_set("sun.sun", "above_horizon")
    await trip(60)
    assert not position
    # The covers move even if the alarm was not armed.
    await trip(600)
    assert position[0].data["position"] == 60
    assert opened[0].data["entity_id"] == "cover.b"
    assert closed[0].data["entity_id"] == "cover.c"
    # Someone was already there.
    await trip(600, OTHER)
    assert len(position) == 1
    hass.states.async_set(OTHER, "not_home")

    freezer.move_to("2026-12-30 21:00:00+00:00")
    await hass.config.async_set_time_zone("Europe/Paris")
    engine.update_routine("arrival", {"covers_when": "hours"})
    await trip(600)
    assert len(position) == 1
    engine.update_routine("arrival", {"covers_when": "always"})
    await trip(600)
    assert len(position) == 2
