"""Work out what each device does during a day.

The random part is drawn from a seed and the date, so the plan of a day stays
the same after a restart and can be shown in advance.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, date, datetime, time, timedelta, tzinfo
from random import Random
from typing import Any

from .const import AUTO, RANDOM

type Interval = tuple[datetime, datetime]
type Sun = Callable[[date], Interval]

MIN_LENGTH = timedelta(minutes=5)


def at(day: date, clock: str, zone: tzinfo) -> datetime:
    """Return a local time of a day, in UTC so that comparisons are exact."""
    return datetime.combine(day, time.fromisoformat(clock), zone).astimezone(UTC)


def resolve(spec: dict[str, Any], day: date, sun: Sun, zone: tzinfo) -> datetime:
    """Return the moment described by the settings."""
    if spec["type"] == "clock":
        return at(day, spec["time"], zone)
    sunrise, sunset = sun(day)
    base = sunrise if spec["type"] == "sunrise" else sunset
    return base + timedelta(minutes=spec["offset"])


def slot_interval(
    slot: dict[str, Any], day: date, sun: Sun, zone: tzinfo
) -> Interval | None:
    """Return the start and the end of a time slot, before the random part."""
    start = resolve(slot["start"], day, sun, zone)
    end = resolve(slot["end"], day, sun, zone)
    # "Until 00:30" is the next day. "Sunset to 20:00" in June is just empty.
    if end <= start and slot["end"]["type"] == "clock" and slot["end"]["time"] < "12:00":
        end = at(day + timedelta(days=1), slot["end"]["time"], zone)
    return (start, end) if end > start else None


def merge(intervals: list[Interval]) -> list[Interval]:
    """Join the intervals that touch each other."""
    result: list[Interval] = []
    for start, end in sorted(intervals):
        if result and start <= result[-1][1]:
            result[-1] = (result[-1][0], max(end, result[-1][1]))
        else:
            result.append((start, end))
    return result


def _dark_parts(interval: Interval, day: date, sun: Sun) -> list[Interval]:
    """Keep only the parts when it is dark outside."""
    parts = []
    for shift in (-1, 0, 1):
        dusk = sun(day + timedelta(days=shift))[1]
        dawn = sun(day + timedelta(days=shift + 1))[0]
        start, end = max(interval[0], dusk), min(interval[1], dawn)
        if end > start:
            parts.append((start, end))
    return parts


def _some_moments(interval: Interval, rng: Random) -> list[Interval]:
    """Cut an interval into random on and off periods."""
    parts = []
    current = interval[0] + timedelta(minutes=rng.randint(0, 20))
    while current < interval[1]:
        end = min(current + timedelta(minutes=rng.randint(20, 60)), interval[1])
        parts.append((current, end))
        current = end + timedelta(minutes=rng.randint(10, 40))
    return parts


def day_plan(
    settings: dict[str, Any], day: date, sun: Sun, zone: tzinfo, seed: str
) -> dict[str, list[Interval]]:
    """Return when each lamp and TV is on, for the slots that start this day."""
    plan: dict[str, list[Interval]] = {}
    for slot in settings["slots"]:
        if not slot["enabled"] or day.weekday() not in slot["days"]:
            continue
        if (whole := slot_interval(slot, day, sun, zone)) is None:
            continue
        for entity_id in settings["devices"]:
            use = slot["devices"].get(entity_id)
            if not use:
                continue
            rng = Random(f"{seed}|{day}|{slot['id']}|{entity_id}")
            jitter = settings["jitter"]
            start = whole[0] + timedelta(minutes=rng.randint(-jitter, jitter))
            end = whole[1] + timedelta(minutes=rng.randint(-jitter, jitter))
            if end <= start:
                continue
            parts = [(start, end)]
            if slot["dark"] and not entity_id.startswith("media_player."):
                parts = _dark_parts((start, end), day, sun)
            if use == RANDOM:
                parts = [p for part in parts for p in _some_moments(part, rng)]
            plan.setdefault(entity_id, []).extend(
                p for p in parts if p[1] - p[0] >= MIN_LENGTH
            )
    return {entity_id: merge(parts) for entity_id, parts in plan.items() if parts}


def season(settings: dict[str, Any], day: date) -> str:
    """Return the season that decides how the covers move."""
    if settings["season"] != AUTO:
        return settings["season"]
    first, last = settings["summer_from"], settings["summer_to"]
    if first <= last:
        summer = first <= day.month <= last
    else:
        summer = day.month >= first or day.month <= last
    return "summer" if summer else "winter"


def cover_plan(
    settings: dict[str, Any],
    entity_id: str,
    day: date,
    sun: Sun,
    zone: tzinfo,
    seed: str,
) -> dict[str, Any]:
    """Return when a cover is open, and when it may be lowered for the heat."""
    name = season(settings, day)
    rules = settings[name]
    rng = Random(f"{seed}|{day}|{entity_id}")
    # Covers follow each other closely, as if someone walked around the house.
    jitter = min(settings["jitter"], 15)
    start = resolve(rules["open"], day, sun, zone) + timedelta(
        minutes=rng.randint(0, jitter)
    )
    end = resolve(rules["close"], day, sun, zone) + timedelta(
        minutes=rng.randint(0, jitter)
    )
    start = max(start, at(day, rules["earliest"], zone))
    end = min(end, at(day, rules["latest"], zone))
    shade = rules.get("shade")
    shade_parts = None
    if shade and shade["enabled"] and settings["covers"][entity_id]["shade"]:
        first = max(start, at(day, shade["start"], zone))
        last = min(end, at(day, shade["end"], zone))
        if last > first:
            shade_parts = (first, last)
    return {
        "season": name,
        "open": (start, end) if end > start else None,
        "shade": shade_parts,
    }


def cover_state(
    settings: dict[str, Any],
    plan: dict[str, Any],
    now: datetime,
    previous: str | None,
    temperature: float | None,
) -> str:
    """Return the wanted position of a cover: open, shade, closed or cold."""
    if not plan["open"] or not plan["open"][0] <= now < plan["open"][1]:
        return "closed"
    rules = settings[plan["season"]]
    cold = rules.get("cold")
    if (
        cold
        and cold["enabled"]
        and temperature is not None
        and temperature < cold["temp"]
        # Once open, it stays open until the evening.
        and previous not in ("open", "shade")
    ):
        return "cold"
    if plan["shade"] and plan["shade"][0] <= now < plan["shade"][1]:
        # Without a thermometer, always protect from the heat. Once lowered,
        # stay so until the end of the period to avoid going up and down.
        if (
            previous == "shade"
            or not settings["temp_entity"]
            or (temperature is not None and temperature >= rules["shade"]["temp"])
        ):
            return "shade"
    return "open"
