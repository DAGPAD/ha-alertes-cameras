"""The simulation: from the alarm to the lamps, the TV and the covers."""

import asyncio
from unittest.mock import patch

import custom_components.alertes_cameras  # noqa: F401
import pytest
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.setup import async_setup_component
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
)

ALARM = "alarm_control_panel.maison"
LAMP, PLUG, TV, COVER = "light.salon", "switch.couloir", "media_player.tv", "cover.sejour"
D = "alertes_cameras"


@pytest.fixture(autouse=True)
def winter_morning(freezer):
    """Start on a winter day at 10:00 in Paris."""
    freezer.move_to("2026-12-30 09:00:00+00:00")


@pytest.fixture
async def house(hass, enable_custom_integrations, hass_ws_client, freezer):
    """Set up the integration in a small house."""
    await hass.config.async_set_time_zone("Europe/Paris")
    hass.config.latitude, hass.config.longitude = 48.85, 2.35
    hass.config.components.update({"camera", "frontend", "panel_custom"})
    await async_setup_component(hass, "http", {})
    await async_setup_component(hass, "websocket_api", {})
    hass.states.async_set(ALARM, "disarmed", {"supported_features": 7})
    calls = []

    def fake(domain, service, state=None):
        async def handle(call):
            entity_id = call.data["entity_id"]
            entity_id = entity_id if isinstance(entity_id, str) else entity_id[0]
            calls.append((service, entity_id, call.data.get("position")))
            if state and entity_id not in house.deaf:
                attributes = hass.states.get(entity_id).attributes
                hass.states.async_set(entity_id, state, attributes)

        hass.services.async_register(domain, service, handle)

    for domain in ("light", "switch", "media_player"):
        fake(domain, "turn_on", "on")
        fake(domain, "turn_off", "off")
    fake("cover", "open_cover", "open")
    fake("cover", "close_cover", "closed")
    fake("cover", "set_cover_position", "open")
    for entity_id in (LAMP, PLUG):
        hass.states.async_set(entity_id, "off")
    # Turn on and turn off.
    hass.states.async_set(TV, "off", {"supported_features": 384})
    hass.states.async_set(COVER, "closed", {"supported_features": 15})
    hass.states.async_set("cover.garage", "closed", {"device_class": "garage"})

    class House:
        deaf = set()

    house = House()
    house.calls = calls
    entry = house.entry = MockConfigEntry(domain=D)
    entry.add_to_hass(hass)
    with patch(f"custom_components.{D}.panel_custom.async_register_panel"):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
        house.main = entry.runtime_data
        house.engine = house.main.presence

        async def change(**changes):
            house.engine.update_settings(changes)
            await hass.async_block_till_done()

        async def go(clock, day="2026-12-30"):
            """Jump to a time in Paris in winter, and run the check."""
            hour, minute = clock.split(":")
            freezer.move_to(f"{day} {int(hour) - 1:02}:{minute}:00+00:00")
            await house.engine.async_tick()

        house.change, house.go = change, go
        await change(jitter=0, devices=[LAMP, TV], covers={COVER: {"open": 100, "shade": True}})
        yield house
        await house.main.async_stop()


def actions(house):
    return [item["action"] for item in house.engine.history]


async def test_nothing_until_started(hass, house):
    hass.states.async_set(ALARM, "armed_away", {"supported_features": 7})
    await house.go("12:30")
    await house.go("19:00")
    assert house.calls == [] and not house.engine.active


async def test_whole_day_with_the_alarm(hass, house):
    await house.change(mode="auto")
    assert house.main.alarm == ALARM
    hass.states.async_set(ALARM, "arming", {"supported_features": 7})
    await hass.async_block_till_done()
    hass.states.async_set(ALARM, "armed_away", {"supported_features": 7})
    await hass.async_block_till_done()
    await house.go("10:14")
    assert not house.engine.active
    await house.go("10:15")
    assert house.engine.active
    # The closed cover is left as it was.
    assert house.calls == []
    await house.go("12:00")
    assert house.calls == [("turn_on", TV, None)]
    await house.go("13:30")
    assert house.calls[1:] == [("turn_off", TV, None)]
    await house.go("17:30")
    assert house.calls[2:] == [("close_cover", COVER, None)]
    await house.go("18:30")
    assert ("turn_on", TV, None) in house.calls[3:]
    # An alarm that does not answer changes nothing.
    hass.states.async_set(ALARM, "unavailable")
    await house.go("18:40")
    assert house.engine.active
    # Back home: everything that was turned on goes off, at once.
    hass.states.async_set(ALARM, "disarmed", {"supported_features": 7})
    await hass.async_block_till_done()
    assert not house.engine.active
    assert hass.states.get(TV).state == "off" and hass.states.get(LAMP).state == "off"


async def test_cover_opens_in_the_morning(hass, house):
    await house.go("06:00")
    await house.change(mode="on")
    assert house.calls == []
    await house.go("09:30")
    assert ("open_cover", COVER, None) in house.calls


async def test_leaves_what_people_turned_on(hass, house):
    hass.states.async_set(TV, "on", {"supported_features": 384})
    await house.go("12:10")
    await house.change(mode="on")
    await house.go("13:40")
    await house.change(mode="off")
    assert house.calls == [] and hass.states.get(TV).state == "on"


async def test_turned_off_by_hand_stays_off(hass, house):
    await house.go("12:10")
    await house.change(mode="on")
    hass.states.async_set(TV, "off", {"supported_features": 384})
    await house.go("12:20")
    await house.go("12:30")
    assert house.calls == [("turn_on", TV, None)]


async def test_editing_the_slot_keeps_control(hass, house):
    await house.go("12:10")
    await house.change(mode="on")
    slots = [dict(slot) for slot in house.engine.settings["slots"]]
    slots[1]["start"] = {**slots[1]["start"], "time": "12:05"}
    await house.change(slots=slots)
    await house.go("13:30")
    assert house.calls == [("turn_on", TV, None), ("turn_off", TV, None)]
    # Stopped then started again during a slot.
    await house.go("12:30")
    await house.change(mode="off")
    await house.change(mode="on")
    assert hass.states.get(TV).state == "on"


async def test_removed_device_is_turned_off(hass, house):
    await house.go("12:10")
    await house.change(mode="on")
    await house.change(devices=[LAMP])
    assert hass.states.get(TV).state == "off"
    assert TV not in house.engine.settings["slots"][1]["devices"]


async def test_keep_on_when_coming_back(hass, house):
    await house.change(stop_off=False)
    await house.go("12:10")
    await house.change(mode="on")
    await house.change(mode="off")
    assert hass.states.get(TV).state == "on"


async def test_restart_keeps_control(hass, house):
    await house.go("12:10")
    await house.change(mode="on")
    await hass.config_entries.async_reload(house.entry.entry_id)
    await hass.async_block_till_done()
    house.engine = house.entry.runtime_data.presence
    assert house.engine.active
    await house.go("13:30")
    assert house.calls == [("turn_on", TV, None), ("turn_off", TV, None)]
    # Home Assistant was off when the cover should have closed.
    await hass.config_entries.async_unload(house.entry.entry_id)
    house.calls.clear()


async def test_silent_device(hass, house):
    house.deaf.add(TV)
    await house.go("12:00")
    await house.change(mode="on")
    for minute in range(1, 9):
        await house.go(f"12:0{minute}")
    assert house.calls == [("turn_on", TV, None)] * 3
    assert actions(house).count("no_answer") == 1
    await house.go("13:30")
    for minute in range(31, 36):
        await house.go(f"13:{minute}")
    assert len(house.calls) == 3 and not house.engine._handled


async def test_failure_does_not_stop_the_others(hass, house):
    hass.services.async_remove("media_player", "turn_on")
    await house.go("18:30")
    slots = [dict(slot) for slot in house.engine.settings["slots"]]
    slots[2]["devices"] = {LAMP: "full", TV: "full"}
    await house.change(mode="on", slots=slots)
    assert hass.states.get(LAMP).state == "on"
    assert "error" in actions(house)


async def test_samsung_tv_wakes_by_network(hass, house):
    source = MockConfigEntry(domain="samsungtv")
    source.add_to_hass(hass)
    device = dr.async_get(hass).async_get_or_create(
        config_entry_id=source.entry_id,
        connections={("mac", "aa:bb:cc:dd:ee:ff")},
    )
    entity_id = er.async_get(hass).async_get_or_create(
        "media_player", "samsungtv", "1", device_id=device.id, suggested_object_id="samsung"
    ).entity_id
    hass.states.async_set(entity_id, "off", {"supported_features": 256})
    await house.go("12:10")
    with patch(f"custom_components.{D}.presence.engine.send_magic_packet") as packet:
        await house.change(mode="on", devices=[entity_id])
    packet.assert_called_once_with("aa:bb:cc:dd:ee:ff")
    assert house.engine.snapshot()["info"][entity_id]["wake"] == "network"
    # It takes a while to start, then it is turned off at the end.
    hass.states.async_set(entity_id, "on", {"supported_features": 256})
    await house.go("12:12")
    await house.go("13:30")
    assert house.calls == [("turn_off", entity_id, None)]


async def test_heat_moves_the_cover_halfway(hass, house):
    hass.states.async_set("sensor.dehors", "20")
    await house.change(season="summer", temp_entity="sensor.dehors", mode="on", devices=[])
    await house.go("13:00")
    assert house.calls == []
    hass.states.async_set("sensor.dehors", "28")
    await house.go("14:00")
    assert house.calls == [("set_cover_position", COVER, 25)]
    # Another cover that only knows open and closed is not closed in full.
    hass.states.async_set(COVER, "open", {"supported_features": 11})
    house.engine._covers[COVER] = "open"
    await house.go("14:01")
    assert len(house.calls) == 1 and actions(house)[0] == "no_position"


async def test_page(hass, house, hass_ws_client, hass_read_only_access_token):
    client = await hass_ws_client(hass)
    await client.send_json_auto_id({"type": f"{D}/presence"})
    assert (await client.receive_json())["success"]
    event = (await client.receive_json())["event"]
    assert [c["entity_id"] for c in event["options"]["covers"]] == [COVER]
    assert event["days"][0]["devices"][TV][0]["from"] == "12:00"
    # The current settings are always accepted as they are.
    await client.send_json_auto_id({"type": f"{D}/presence_settings", "changes": event["settings"]})
    while (reply := await client.receive_json())["type"] != "result":
        pass
    assert reply["success"], reply
    for changes in (
        {"covers": {"cover.garage": {"open": 100, "shade": True}}},
        {"devices": ["lock.porte"]},
        {"delay": -1},
        {"slots": [{"id": "x"}]},
    ):
        await client.send_json_auto_id({"type": f"{D}/presence_settings", "changes": changes})
        while (reply := await client.receive_json())["type"] != "result":
            pass
        assert not reply["success"], changes
    guest = await hass_ws_client(hass, hass_read_only_access_token)
    await guest.send_json_auto_id({"type": f"{D}/presence_settings", "changes": {"mode": "on"}})
    assert (await guest.receive_json())["error"]["code"] == "unauthorized"


async def test_try_a_lamp(hass, house):
    with patch(f"custom_components.{D}.presence.engine.TEST_HOLD", 0):
        assert await house.engine.async_test(LAMP)
    assert house.calls == [("turn_on", LAMP, None), ("turn_off", LAMP, None)]


NIGHT = {"covers": [COVER], "covers_away": True}


async def settle(hass):
    """Let the background tasks start, without waiting for a siren to end."""
    for _ in range(5):
        await asyncio.sleep(0)
    await hass.async_block_till_done()


async def away(hass, house, clock):
    """Leave the house with the simulation on automatic."""
    await house.go("08:00")
    await house.change(mode="auto", delay=0)
    hass.states.async_set(ALARM, "armed_away", {"supported_features": 7})
    await hass.async_block_till_done()
    await house.go(clock)
    house.calls.clear()


async def test_night_respects_the_simulation(hass, house):
    house.main.update_routine("night", NIGHT)
    await away(hass, house, "12:30")
    assert house.engine.controls(COVER)
    house.main.routines._close_for_night()
    await settle(hass)
    assert house.calls == []
    # In the evening both agree: a cover that was left open is closed.
    await house.go("20:00")
    house.calls.clear()
    house.main.routines._close_for_night()
    await settle(hass)
    assert house.calls == [("close_cover", COVER, None)]


async def test_nothing_moves_during_an_alert(hass, house):
    hass.states.async_set("binary_sensor.fumee", "off")
    house.main.update_routine(
        "smoke", {"enabled": True, "sensors": ["binary_sensor.fumee"], "covers": [COVER]}
    )
    house.main.update_routine("night", NIGHT)
    await away(hass, house, "12:30")
    hass.states.async_set("binary_sensor.fumee", "on")
    await settle(hass)
    assert house.calls == [("open_cover", COVER, None)]
    # Even when the noise is stopped by hand, the way out stays open.
    house.main.routines.stop_signal("smoke")
    await house.go("19:00")
    house.main.routines._close_for_night()
    await settle(hass)
    assert len(house.calls) == 1
    hass.states.async_set("binary_sensor.fumee", "off")
    await house.go("19:01")
    assert ("close_cover", COVER, None) in house.calls


async def test_takes_over_the_old_integration(hass, house, hass_storage):
    """The old one runs with a lamp on; nothing moves here until it stops."""
    old = MockConfigEntry(domain="simulation_presence")
    old.add_to_hass(hass)
    await house.go("12:10")
    before = house.engine.settings
    await house.change(devices=[], covers={})
    house.main.update_settings({"alarm": None})
    saved = {**before, "mode": "on", "devices": [TV], "alarm": ALARM}
    saved["covers"] = {COVER: {"open": 60, "shade": False}}
    hass_storage["simulation_presence"] = {
        "version": 1,
        "key": "simulation_presence",
        "data": {
            "settings": saved,
            "seed": "abc",
            "active": True,
            "history": [],
            "handled": {
                TV: {"key": "x", "mine": True, "seen": True, "tries": 1, "off_tries": 0, "wait": 0, "at": 0}
            },
            "covers": {COVER: "open"},
            "alarm_mode": None,
            "away_since": None,
        },
    }
    hass.states.async_set(TV, "on", {"supported_features": 384})
    await house.change(mode="on")
    await house.go("12:15")
    assert not house.engine.active and house.calls == []
    assert house.engine.snapshot()["old"] == {"runs": True, "import": True}

    await house.engine.async_take_over()
    await hass.async_block_till_done()
    assert old.disabled_by is not None
    assert house.engine.snapshot()["old"] == {"runs": False, "import": False}
    assert house.main.alarm == ALARM and "alarm" not in house.engine.settings
    assert house.engine.settings["covers"] == {COVER: {"open": 60, "shade": False}}
    assert house.engine.active and house.calls == []
    # What the old one turned on is turned off at the end.
    await house.go("13:30")
    assert ("turn_off", TV, None) in house.calls

    # Turned on again by hand: this one stops at once.
    await hass.config_entries.async_set_disabled_by(old.entry_id, None)
    await hass.async_block_till_done()
    assert not house.engine.active


async def test_coming_back_opens_the_covers_and_stops(hass, house):
    async def disarm(call):
        hass.states.async_set(ALARM, "disarmed", {"supported_features": 7})

    hass.services.async_register("alarm_control_panel", "alarm_disarm", disarm)
    hass.states.async_set("person.moi", "not_home")
    house.main.update_routine("common", {"people": ["person.moi"]})
    house.main.update_routine(
        "arrival", {"enabled": True, "covers": {COVER: 100}, "covers_when": "always"}
    )
    await away(hass, house, "20:00")
    assert house.engine.active
    house.calls.clear()
    hass.states.async_set("person.moi", "home")
    await hass.async_block_till_done(wait_background_tasks=True)
    assert not house.engine.active
    assert ("open_cover", COVER, None) in house.calls
    house.calls.clear()
    await house.go("20:05")
    assert house.calls == []


async def test_leaving_turns_off_what_was_left_on(hass, house):
    off = []

    async def turn_off(call):
        off.append(call.data["entity_id"])

    async def arm(call):
        hass.states.async_set(ALARM, "armed_away", {"supported_features": 7})

    hass.services.async_register("homeassistant", "turn_off", turn_off)
    hass.services.async_register("alarm_control_panel", "alarm_arm_away", arm)
    hass.states.async_set("person.moi", "home")
    hass.states.async_set(LAMP, "on")
    hass.states.async_set(TV, "on", {"supported_features": 384})
    house.main.update_routine("common", {"people": ["person.moi"]})
    house.main.update_routine(
        "departure", {"enabled": True, "delay": 0, "turn_off": [LAMP, PLUG, TV]}
    )
    await house.go("12:10")
    hass.states.async_set("person.moi", "not_home")
    await settle(hass)
    # The plug was already off.
    assert LAMP in str(off) and TV in str(off) and PLUG not in str(off)
    assert hass.states.get(ALARM).state == "armed_away"

    # Later the simulation turns the TV on: it is not turned off again.
    hass.states.async_set(LAMP, "on")
    hass.states.async_set(TV, "off", {"supported_features": 384})
    await house.change(mode="on")
    assert hass.states.get(TV).state == "on"
    off.clear()
    await house.main.routines._switch_off()
    assert str(off).count(LAMP) == 1 and TV not in str(off)


async def test_lights_of_the_arrival_stay_on(hass, house, freezer):
    async def disarm(call):
        hass.states.async_set(ALARM, "disarmed", {"supported_features": 7})

    async def turn_on(call):
        house.calls.append(("arrival", call.data["entity_id"], None))

    hass.services.async_register("alarm_control_panel", "alarm_disarm", disarm)
    hass.services.async_register("homeassistant", "turn_on", turn_on)
    house.main.update_routine("common", {"people": ["person.moi"]})
    house.main.update_routine("arrival", {"enabled": True, "turn_on": [LAMP]})
    slots = [dict(slot) for slot in house.engine.settings["slots"]]
    slots[2]["devices"] = {LAMP: "full", TV: "full"}
    await house.change(slots=slots)
    for sun, lit in (("below_horizon", True), ("above_horizon", False)):
        hass.states.async_set("sun.sun", sun)
        hass.states.async_set("person.moi", "not_home")
        await away(hass, house, "20:00")
        assert hass.states.get(LAMP).state == hass.states.get(TV).state == "on"
        hass.states.async_set("person.moi", "home")
        await settle(hass)
        assert not house.engine.active
        # The simulation only turns off what the arrival does not use.
        assert hass.states.get(TV).state == "off"
        assert (hass.states.get(LAMP).state == "on") is lit
        assert (("arrival", LAMP, None) in house.calls) is lit
        hass.states.async_set(LAMP, "off")
