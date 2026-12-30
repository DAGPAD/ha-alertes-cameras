"""Constants and starting settings of the simulation."""

from __future__ import annotations

from typing import Any

from ..const import ARMED_MODES, DOMAIN

__all__ = ["ARMED_MODES", "DOMAIN"]

STORE_KEY = f"{DOMAIN}.presence"
SIGNAL_UPDATE = f"{DOMAIN}_presence_update"
# The separate integration that did this job before version 3.
OLD_DOMAIN = "simulation_presence"

OFF, AUTO, ON = "off", "auto", "on"
RUN_MODES = [OFF, AUTO, ON]

LAMP_DOMAINS = ("light", "switch", "input_boolean")
TV_DOMAIN = "media_player"
# Openings that must never be moved by the simulation.
FORBIDDEN_COVERS = {"garage", "gate", "door"}

FULL, RANDOM = "full", "random"
ALL_DAYS = [0, 1, 2, 3, 4, 5, 6]


def moment(kind: str, time: str = "12:00", offset: int = 0) -> dict[str, Any]:
    """Describe a time of the day: fixed, or around sunrise or sunset."""
    return {"type": kind, "time": time, "offset": offset}


def default_settings() -> dict[str, Any]:
    """Return the settings of a new installation."""
    return {
        "mode": OFF,
        "alarm_modes": ["armed_away", "armed_vacation"],
        "delay": 15,
        "jitter": 15,
        "stop_off": True,
        "devices": [],
        "slots": [
            {
                "id": "matin",
                "name": "Matin",
                "enabled": True,
                "days": ALL_DAYS[:],
                "start": moment("clock", "07:00"),
                "end": moment("clock", "08:30"),
                "dark": True,
                "devices": {},
            },
            {
                "id": "midi",
                "name": "Midi",
                "enabled": True,
                "days": ALL_DAYS[:],
                "start": moment("clock", "12:00"),
                "end": moment("clock", "13:30"),
                "dark": False,
                "devices": {},
            },
            {
                "id": "soir",
                "name": "Soir",
                "enabled": True,
                "days": ALL_DAYS[:],
                "start": moment("clock", "18:30"),
                "end": moment("clock", "23:00"),
                "dark": True,
                "devices": {},
            },
        ],
        "covers": {},
        "season": AUTO,
        "summer_from": 5,
        "summer_to": 9,
        "temp_entity": None,
        "winter": {
            "open": moment("sunrise", "08:00", 15),
            "close": moment("sunset", "18:00", 15),
            "earliest": "07:30",
            "latest": "20:00",
            "cold": {"enabled": False, "temp": 0},
        },
        "summer": {
            "open": moment("sunrise", "08:00", 15),
            "close": moment("sunset", "21:30", 30),
            "earliest": "07:30",
            "latest": "22:30",
            "shade": {
                "enabled": True,
                "start": "12:00",
                "end": "18:00",
                "position": 25,
                "temp": 26,
            },
        },
    }


# What a new device does in the starting time slots.
DEFAULT_USE = {
    "lamp": {"matin": FULL, "soir": RANDOM},
    "tv": {"midi": FULL, "soir": FULL},
}
