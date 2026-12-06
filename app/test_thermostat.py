"""
Tests for the thermostat's decision.

Run them with:
    python test_thermostat.py

Each line checks one situation. If everything is right, it prints "All tests passed".
If something is wrong, it stops and shows which test failed.
"""

import thermostat
from thermostat import decide

TARGET = 20.0          # so heating starts below 19.7 and stops at 20.2
LONG_AGO = 60          # minutes - the boiler is free to switch
JUST_NOW = 1           # minutes - inside the 5-minute protection time


def check(name, result, expected_heat):
    heat, reason = result
    assert heat == expected_heat, f"FAILED: {name} -> heat={heat}, reason='{reason}'"
    print(f"ok  {name:<55} -> {'HEAT' if heat else 'off '}  ({reason})")


# Not heating yet
check("cold room, not heating -> start", decide(19.5, TARGET, False, LONG_AGO), True)
check("just under target (in the gap) -> stay off", decide(19.8, TARGET, False, LONG_AGO), False)
check("exactly at start point 19.7 -> start", decide(19.7, TARGET, False, LONG_AGO), True)
check("warm room -> stay off", decide(21.0, TARGET, False, LONG_AGO), False)

# Already heating
check("heating, still under 20.2 -> keep heating", decide(20.1, TARGET, True, LONG_AGO), True)
check("heating, reached 20.2 -> stop", decide(20.2, TARGET, True, LONG_AGO), False)

# Boiler protection (short cycling)
check("cold, but switched off 1 min ago -> wait", decide(19.0, TARGET, False, JUST_NOW), False)
check("warm, but switched on 1 min ago -> keep going", decide(20.5, TARGET, True, JUST_NOW), True)

# Safety
check("no room temperature -> stop heating", decide(None, TARGET, True, JUST_NOW), False)

print(f"\nAll tests passed. (Min on/off time: {thermostat.MIN_ON_MINUTES:g}/{thermostat.MIN_OFF_MINUTES:g} min)")
