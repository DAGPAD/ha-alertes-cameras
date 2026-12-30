"""Schedule and level."""

from datetime import datetime

import pytest
from custom_components.alertes_cameras.rules import default_rule, in_schedule, level_for


@pytest.mark.parametrize(
    ("start", "end", "days", "now", "expected"),
    [
        ("08:00", "18:00", [2], "2026-12-30 08:00", True),  # Wednesday
        ("08:00", "18:00", [2], "2026-12-30 18:00", False),
        ("08:00", "18:00", [3], "2026-12-30 12:00", False),
        ("22:00", "07:00", [2], "2026-12-30 23:00", True),
        ("22:00", "07:00", [2], "2026-12-31 06:59", True),
        ("22:00", "07:00", [2], "2026-12-30 06:59", False),
        ("22:00", "07:00", [2], "2026-12-30 12:00", False),
        ("00:00", "00:00", [2], "2026-12-30 12:00", True),
        ("08:00", "08:00", [2], "2026-12-31 07:00", True),
    ],
)
def test_schedule(start, end, days, now, expected):
    schedule = {"enabled": True, "start": start, "end": end, "days": days}
    assert in_schedule(schedule, datetime.fromisoformat(now)) is expected
    assert in_schedule({**schedule, "enabled": False}, datetime.fromisoformat(now))


def test_unknown_mode_uses_strongest():
    rule = default_rule("person")
    assert level_for(rule, "disarmed", []) == "off"
    assert level_for(rule, None, ["disarmed", "armed_home", "armed_away"]) == "critical"
