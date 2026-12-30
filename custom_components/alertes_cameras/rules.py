"""Decide whether a detection sends an alert, and how strong it is."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from .const import ALWAYS, LEVELS, MODES

DEFAULT_SCHEDULE = {
    "enabled": False,
    "start": "22:00",
    "end": "07:00",
    "days": [0, 1, 2, 3, 4, 5, 6],
}


def default_rule(kind: str) -> dict[str, Any]:
    """Return the settings of a detection that was never changed."""
    levels = dict.fromkeys([*MODES, ALWAYS], "off")
    if kind == "person":
        levels.update(
            armed_home="normal",
            armed_night="critical",
            armed_away="critical",
            armed_vacation="critical",
            armed_custom_bypass="normal",
            always="normal",
        )
    elif kind == "vehicle":
        levels.update(armed_away="normal", armed_vacation="normal")
    elif kind == "visitor":
        levels = dict.fromkeys(levels, "normal")
    elif kind == "tamper":
        levels = dict.fromkeys(levels, "critical")
    return {"levels": levels, "schedule": dict(DEFAULT_SCHEDULE), "cooldown": 2}


def merge_rule(rule: dict[str, Any], changes: dict[str, Any]) -> dict[str, Any]:
    """Return the rule with some values replaced."""
    return {
        "levels": {**rule["levels"], **changes.get("levels", {})},
        "schedule": {**rule["schedule"], **changes.get("schedule", {})},
        "cooldown": changes.get("cooldown", rule["cooldown"]),
    }


def in_schedule(schedule: dict[str, Any], now: datetime) -> bool:
    """Tell whether alerts are allowed at this local time."""
    if not schedule["enabled"]:
        return True
    start, end, time = schedule["start"], schedule["end"], now.strftime("%H:%M")
    day = now
    if start < end:
        inside = start <= time < end
    else:
        # The period goes past midnight and belongs to the day it started.
        inside = time >= start or time < end
        if time < start:
            day = now - timedelta(days=1)
    return inside and day.weekday() in schedule["days"]


def level_for(rule: dict[str, Any], mode: str | None, modes: list[str]) -> str:
    """Return the level for an alarm mode.

    When the mode is unknown, use the strongest level rather than stay silent.
    """
    if mode is not None:
        return rule["levels"].get(mode, "off")
    return max((rule["levels"].get(m, "off") for m in modes), key=LEVELS.index)
