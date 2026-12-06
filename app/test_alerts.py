"""
Tests for the alert decisions.

Run them with:
    python test_alerts.py

If everything is right, it prints "All tests passed".
"""

from alerts import check, new_state

LOW = 16.0             # alert temperature
TARGET = 21.0
MIN = 60               # one minute, in seconds


def run(name, readings, expected_titles):
    """Feed a list of (minute, room_temp) readings in order, and check the titles sent."""
    state = new_state()
    sent = []
    for minute, temp in readings:
        messages, state = check(temp, LOW, TARGET, state, minute * MIN)
        sent += [m["title"] for m in messages]
    assert sent == expected_titles, f"FAILED: {name}\n   sent:     {sent}\n   expected: {expected_titles}"
    print(f"ok  {name:<52} -> {sent if sent else 'nothing'}")


run("warm room: no alerts", [(0, 20.0), (1, 19.5), (2, 20.2)], [])
run("goes cold: one alert, not one every check", [(0, 17.0), (1, 15.8), (2, 15.7), (3, 15.6)],
    ["Living room is cold"])
run("still cold after an hour: one reminder", [(0, 15.8), (30, 15.5), (60, 15.4), (61, 15.4)],
    ["Living room is cold", "Living room still cold"])
run("warms up: 'warm again' only above 16.5", [(0, 15.8), (5, 16.2), (6, 16.4), (7, 16.6)],
    ["Living room is cold", "Living room warm again"])
run("hovering at 16: no on/off/on/off messages", [(0, 15.9), (1, 16.1), (2, 15.9), (3, 16.1), (4, 15.9)],
    ["Living room is cold"])
run("sensor stops: one alert", [(0, 19.0), (1, None), (2, None)], ["Room sensor stopped"])
run("sensor stops for an hour: one reminder", [(0, None), (59, None), (60, None)],
    ["Room sensor stopped", "Room sensor still not sending"])
run("sensor comes back", [(0, None), (5, 19.0)], ["Room sensor stopped", "Room sensor is back"])
run("sensor comes back cold: both messages", [(0, None), (5, 15.0)],
    ["Room sensor stopped", "Room sensor is back", "Living room is cold"])

print("\nAll tests passed.")
