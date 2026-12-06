"""
Tests for the schedule sums.

Run them with:
    python test_schedule.py

If everything is right, it prints "All tests passed".
"""

from datetime import datetime

from settings import next_change, scheduled_temp, target_at

SCHEDULE = [
    {"time": "06:30", "temp": 21.0},
    {"time": "09:00", "temp": 18.0},
    {"time": "16:00", "temp": 21.0},
    {"time": "22:30", "temp": 17.0},
]


def at(hhmm):
    """A date and time on 5 December 2026, for testing."""
    return datetime.strptime(f"2026-12-05 {hhmm}", "%Y-%m-%d %H:%M")


def check(name, result, expected):
    assert result == expected, f"FAILED: {name} -> got {result}, expected {expected}"
    print(f"ok  {name:<52} -> {result}")


# Which temperature is the schedule asking for?
check("07:00 is in the 06:30 slot", scheduled_temp(SCHEDULE, at("07:00")), 21.0)
check("exactly 09:00 starts the 09:00 slot", scheduled_temp(SCHEDULE, at("09:00")), 18.0)
check("08:59 is still the 06:30 slot", scheduled_temp(SCHEDULE, at("08:59")), 21.0)
check("03:00 at night uses last night's 22:30", scheduled_temp(SCHEDULE, at("03:00")), 17.0)

# When is the next change?
check("at 07:00 the next change is 09:00", next_change(SCHEDULE, at("07:00")), at("09:00"))
check("at 23:00 the next change is 06:30 tomorrow",
      next_change(SCHEDULE, at("23:00")), datetime(2026, 12, 6, 6, 30))
check("one time only: next change is tomorrow",
      next_change([{"time": "07:00", "temp": 20.0}], at("08:00")), datetime(2026, 12, 6, 7, 0))

# Overrides (turning the ring)
override = {"temp": 23.0, "until": at("16:00").isoformat()}
settings = {"schedule": SCHEDULE, "override": override}
check("override is used before it ends", target_at(settings, at("12:00")), (23.0, at("16:00")))
check("override ends exactly at 16:00", target_at(settings, at("16:00")), (21.0, None))
check("no override: follow the schedule",
      target_at({"schedule": SCHEDULE, "override": None}, at("12:00")), (18.0, None))

print("\nAll tests passed.")
