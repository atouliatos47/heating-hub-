"""
Saves the app's settings in settings.json, so they survive a restart:

  - the daily schedule: times of day, and the temperature from each time
  - an override: when someone turns the ring, that temperature lasts
    until the next schedule time
  - the alert temperature: below this, both iPhones get a "cold" alert

The target temperature is never saved. It is worked out from these two
every time it is needed - so it is always right for the time of day.

The file is settings.json, next to this file. It is made the first time we save.
"""

import copy
import json
import os
import threading
from datetime import datetime, timedelta

SETTINGS_FILE = os.path.join(os.path.dirname(__file__), "settings.json")

# The server decides what is allowed, not the phone.
MIN_TEMP = 5.0
MAX_TEMP = 30.0
MAX_SCHEDULE_TIMES = 8

DEFAULTS = {
    "schedule": [
        {"time": "06:30", "temp": 21.0},
        {"time": "22:30", "temp": 17.0},
    ],
    "override": None,     # for example {"temp": 22.0, "until": "2026-12-05T22:30:00"}
    "alert_low": 16.0,    # send "Living room is cold" below this temperature
}

ALERT_LOWEST = 5.0
ALERT_HIGHEST = 25.0

# Two phones could save at the same moment. The lock makes them take turns.
_lock = threading.Lock()


# ---------------------------------------------------------------
# Reading and writing the file
# ---------------------------------------------------------------

def load():
    """Read the settings file. If it is missing or broken, use the defaults."""
    try:
        with open(SETTINGS_FILE, encoding="utf-8") as file:
            saved = json.load(file)
    except (FileNotFoundError, ValueError):
        saved = {}
    settings = copy.deepcopy(DEFAULTS)     # a fresh copy, so we never change DEFAULTS by mistake
    for key in DEFAULTS:
        if key in saved:
            settings[key] = saved[key]
    return settings


def save(settings):
    """
    Write the settings safely: first to a temporary file, then swap it in.
    If the power goes off halfway through, the old file is still complete.
    """
    temp_file = SETTINGS_FILE + ".tmp"
    with open(temp_file, "w", encoding="utf-8") as file:
        json.dump(settings, file, indent=2)
    os.replace(temp_file, SETTINGS_FILE)


# ---------------------------------------------------------------
# Checking values
# ---------------------------------------------------------------

def check_temp(value):
    """A temperature must be a number from 5 to 30. It is rounded to the nearest 0.5."""
    try:
        temp = float(value)
    except (TypeError, ValueError):
        raise ValueError("Temperature must be a number")
    if not MIN_TEMP <= temp <= MAX_TEMP:
        raise ValueError(f"Temperature must be between {MIN_TEMP:g} and {MAX_TEMP:g} °C")
    return round(temp * 2) / 2        # 21.3 -> 21.5, 20.1 -> 20.0


def check_time(text):
    """A time must look like 06:30. Returns it written the same way every time."""
    try:
        return datetime.strptime(str(text), "%H:%M").strftime("%H:%M")
    except ValueError:
        raise ValueError(f"'{text}' is not a time like 06:30")


# ---------------------------------------------------------------
# The sums - no files here, so they are easy to test (see test_schedule.py)
# ---------------------------------------------------------------

def minutes_of(hhmm):
    """'06:30' -> 390 (minutes after midnight)."""
    hours, mins = hhmm.split(":")
    return int(hours) * 60 + int(mins)


def scheduled_temp(schedule, now):
    """
    The schedule's temperature at this moment. The schedule is sorted by time.
    Before the first time of the day, the LAST time from yesterday still applies
    (at 03:00, the 22:30 setting from last night is still running).
    """
    now_minutes = now.hour * 60 + now.minute
    current = schedule[-1]
    for entry in schedule:
        if minutes_of(entry["time"]) <= now_minutes:
            current = entry
    return current["temp"]


def next_change(schedule, now):
    """The next schedule time after now, as a date and time (today, or tomorrow)."""
    now_minutes = now.hour * 60 + now.minute
    for entry in schedule:
        if minutes_of(entry["time"]) > now_minutes:
            hours, mins = entry["time"].split(":")
            return now.replace(hour=int(hours), minute=int(mins), second=0, microsecond=0)
    # Nothing later today: it is the first time tomorrow
    hours, mins = schedule[0]["time"].split(":")
    tomorrow = now + timedelta(days=1)
    return tomorrow.replace(hour=int(hours), minute=int(mins), second=0, microsecond=0)


def target_at(settings, now):
    """
    The target at this moment. Returns (temp, until).
    "until" is when the override ends, or None if we are following the schedule.
    """
    override = settings.get("override")
    if override:
        until = datetime.fromisoformat(override["until"])
        if now < until:
            return override["temp"], until
    return scheduled_temp(settings["schedule"], now), None


# ---------------------------------------------------------------
# Used by the web app and the thermostat
# ---------------------------------------------------------------

def get_target():
    """The temperature to aim for right now."""
    temp, _until = target_at(load(), datetime.now())
    return temp


def get_target_info():
    """Everything the screen needs about the target."""
    settings = load()
    now = datetime.now()
    temp, until = target_at(settings, now)
    upcoming = next_change(settings["schedule"], now)
    return {
        "temp": temp,
        "override_until": until.strftime("%H:%M") if until else None,
        "next_time": upcoming.strftime("%H:%M"),
        "next_temp": scheduled_temp(settings["schedule"], upcoming),
    }


def set_target(value):
    """
    Someone turned the ring. Keep this temperature until the next schedule time.
    Returns (temp, until). until is None if it simply matches the schedule.
    """
    temp = check_temp(value)
    with _lock:
        settings = load()
        now = datetime.now()
        if temp == scheduled_temp(settings["schedule"], now):
            settings["override"] = None        # same as the schedule anyway - no override needed
            until = None
        else:
            until = next_change(settings["schedule"], now)
            settings["override"] = {"temp": temp, "until": until.isoformat()}
        save(settings)
    return temp, until


def cancel_override():
    """'Back to schedule': forget the ring change."""
    with _lock:
        settings = load()
        settings["override"] = None
        save(settings)


def get_alert_low():
    return load()["alert_low"]


def set_alert_low(value):
    """The temperature below which both iPhones get a 'Living room is cold' alert."""
    try:
        temp = float(value)
    except (TypeError, ValueError):
        raise ValueError("Alert temperature must be a number")
    if not ALERT_LOWEST <= temp <= ALERT_HIGHEST:
        raise ValueError(f"Alert temperature must be between {ALERT_LOWEST:g} and {ALERT_HIGHEST:g} °C")
    temp = round(temp * 2) / 2
    with _lock:
        settings = load()
        settings["alert_low"] = temp
        save(settings)
    return temp


def get_schedule():
    return load()["schedule"]


def set_schedule(entries):
    """
    Check and save a new schedule. Returns it sorted by time.
    Saving a new schedule also cancels any override - the new plan starts now.
    """
    if not isinstance(entries, list):
        raise ValueError("The schedule must be a list of times")
    if not entries:
        raise ValueError("The schedule needs at least one time")
    if len(entries) > MAX_SCHEDULE_TIMES:
        raise ValueError(f"The schedule can have up to {MAX_SCHEDULE_TIMES} times")

    clean = []
    for entry in entries:
        if not isinstance(entry, dict):
            raise ValueError("Each schedule row needs a time and a temperature")
        clean.append({"time": check_time(entry.get("time")), "temp": check_temp(entry.get("temp"))})

    times = [entry["time"] for entry in clean]
    if len(set(times)) != len(times):
        raise ValueError("Two rows have the same time")

    clean.sort(key=lambda entry: minutes_of(entry["time"]))
    with _lock:
        settings = load()
        settings["schedule"] = clean
        settings["override"] = None
        save(settings)
    return clean
