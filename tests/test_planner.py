"""The plan of a day, without Home Assistant running."""

from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

from custom_components.alertes_cameras.presence.const import default_settings, moment
from custom_components.alertes_cameras.presence.planner import (
    cover_plan,
    cover_state,
    day_plan,
)

PARIS = ZoneInfo("Europe/Paris")
LAMP, TV, COVER = "light.salon", "media_player.tv", "cover.sejour"
WINTER, SUMMER = date(2026, 12, 30), date(2026, 7, 1)


def sun(day):
    hours = ((8, 44), (17, 0)) if day.month in (11, 12, 1, 2) else ((5, 50), (21, 58))
    return tuple(
        datetime(day.year, day.month, day.day, h, m, tzinfo=PARIS).astimezone(UTC)
        for h, m in hours
    )


def local(day, hour, minute=0):
    return datetime(day.year, day.month, day.day, hour, minute, tzinfo=PARIS)


def make(use="full", **changes):
    settings = {**default_settings(), "devices": [LAMP, TV], "jitter": 0, **changes}
    for slot in settings["slots"]:
        slot["devices"] = {LAMP: use, TV: use}
    settings["covers"] = {COVER: {"open": 100, "shade": True}}
    return settings


def plan(settings, day=WINTER, seed="s"):
    return day_plan(settings, day, sun, PARIS, seed)


def test_midday_is_simulated_in_daylight():
    assert (local(WINTER, 12), local(WINTER, 13, 30)) in plan(make())[LAMP]


def test_lamps_only_in_the_dark_but_tv_always():
    result = plan(make(), SUMMER)
    # In July the morning lamp stays off, and the evening one waits for sunset.
    assert result[LAMP] == [
        (local(SUMMER, 12), local(SUMMER, 13, 30)),
        (local(SUMMER, 21, 58), local(SUMMER, 23)),
    ]
    assert len(result[TV]) == 3


def test_after_midnight_and_empty_slot():
    settings = make()
    settings["slots"] = settings["slots"][2:]
    settings["slots"][0]["end"] = moment("clock", "00:30")
    assert plan(settings)[LAMP][0][1] == local(date(2026, 12, 31), 0, 30)
    # Sunset is after 20:00 in July: nothing, and not 22 hours of light.
    settings["slots"][0].update(
        start=moment("sunset"), end=moment("clock", "20:00")
    )
    assert plan(settings, SUMMER) == {}


def test_random_part_is_stable_and_changes_every_day():
    settings = make("random", jitter=20)
    assert plan(settings) == plan(settings)
    assert plan(settings) != plan(settings, seed="other")
    other = plan(settings, WINTER + timedelta(days=1))
    shift = timedelta(days=1)
    assert [(a + shift, b + shift) for a, b in plan(settings)[LAMP]] != other[LAMP]
    for start, end in plan(settings)[LAMP]:
        assert end - start >= timedelta(minutes=5)


def test_days_and_disabled_slots():
    settings = make()
    for slot in settings["slots"]:
        slot["days"] = [5, 6]  # 30 December 2026 is a Wednesday.
    assert plan(settings) == {}
    settings = make()
    for slot in settings["slots"]:
        slot["enabled"] = False
    assert plan(settings) == {}


def covers(settings, day):
    return cover_plan(settings, COVER, day, sun, PARIS, "s")


def test_covers_follow_the_season():
    winter = covers(make(), WINTER)
    assert winter["season"] == "winter" and winter["shade"] is None
    assert winter["open"] == (local(WINTER, 8, 59), local(WINTER, 17, 15))
    summer = covers(make(), SUMMER)
    # Never before 7:30, never after 22:30.
    assert summer["open"] == (local(SUMMER, 7, 30), local(SUMMER, 22, 28))
    assert summer["shade"] == (local(SUMMER, 12), local(SUMMER, 18))
    assert covers(make(season="winter"), SUMMER)["season"] == "winter"
    assert covers(make(summer_from=11, summer_to=2), WINTER)["season"] == "summer"


def test_heat():
    settings = make(temp_entity="sensor.dehors")
    day = covers(settings, SUMMER)

    def state(hour, previous, temp):
        return cover_state(settings, day, local(SUMMER, hour), previous, temp)

    assert state(6, None, 30) == "closed"
    assert state(9, "closed", 30) == "open"
    assert state(13, "open", 22) == "open"
    assert state(14, "open", 27) == "shade"
    assert state(15, "shade", 25) == "shade"
    assert state(18, "shade", 30) == "open"
    assert state(23, "open", 30) == "closed"
    assert state(14, "open", None) == "open"
    settings["temp_entity"] = None
    assert state(14, "open", None) == "shade"


def test_cold():
    settings = make(temp_entity="sensor.dehors")
    settings["winter"]["cold"] = {"enabled": True, "temp": 0}
    day = covers(settings, WINTER)

    def state(previous, temp):
        return cover_state(settings, day, local(WINTER, 10), previous, temp)

    assert state("closed", -3) == "cold"
    assert state("cold", 1) == "open"
    assert state("open", -3) == "open"
    assert state("closed", None) == "open"
