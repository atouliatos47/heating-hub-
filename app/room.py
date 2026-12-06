"""
The living room temperature, sent by the room sensor (the D1 mini) over Wi-Fi.

The sensor sends:   POST /api/room   {"temp": 20.4, "sensor": "ds18b20"}
with the header:    X-Sensor-Key: <the key in sensor_key.txt>

The key stops anyone else on the Wi-Fi sending fake temperatures.
To see the key (to put it in the sensor's secrets.h), run:
    python room.py

The sensor talks to the server over the home Wi-Fi only, not over the internet.
So it keeps working even if the internet is down.
"""

import json
import os
import secrets
import time

ROOM_FILE = os.path.join(os.path.dirname(__file__), "room_reading.json")
KEY_FILE = os.path.join(os.path.dirname(__file__), "sensor_key.txt")

# A reading older than this is not trusted (the sensor may be broken or unplugged).
MAX_AGE_SECONDS = float(os.environ.get("ROOM_MAX_AGE_SECONDS", "600"))   # 10 minutes

# A living room is never colder than -10 °C or hotter than 50 °C.
# Anything outside that means the sensor is broken, so we refuse it.
LOWEST = -10.0
HIGHEST = 50.0


def sensor_key():
    """The sensor's secret key. Made the first time, then kept in sensor_key.txt (not in GitHub)."""
    try:
        with open(KEY_FILE, encoding="utf-8") as file:
            return file.read().strip()
    except FileNotFoundError:
        key = secrets.token_hex(16)
        with open(KEY_FILE, "w", encoding="utf-8") as file:
            file.write(key)
        return key


def key_ok(given):
    """
    True if the sensor sent the right key.
    compare_digest takes the same time whether the key is nearly right or totally wrong,
    so nobody can guess it letter by letter by timing the answers.
    """
    return secrets.compare_digest(str(given or ""), sensor_key())


def save_reading(temp, sensor):
    """Check a new reading and save it. Raises ValueError if it can't be right."""
    try:
        value = float(temp)
    except (TypeError, ValueError):
        raise ValueError("Temperature must be a number")
    if not LOWEST <= value <= HIGHEST:
        raise ValueError(f"{value} °C can't be right - is the sensor broken?")

    reading = {"temp": round(value, 1), "sensor": str(sensor or "unknown")[:20], "time": time.time()}
    temp_file = ROOM_FILE + ".tmp"
    with open(temp_file, "w", encoding="utf-8") as file:
        json.dump(reading, file, indent=2)
    os.replace(temp_file, ROOM_FILE)
    return reading["temp"]


def latest():
    """The last reading from the sensor, with its age in seconds. None if there is none."""
    try:
        with open(ROOM_FILE, encoding="utf-8") as file:
            reading = json.load(file)
    except (FileNotFoundError, ValueError):
        return None
    reading["age"] = time.time() - reading.get("time", 0)
    return reading


def current():
    """
    The room temperature to use. Returns (temp, source, age_seconds).
    If the sensor's last reading is fresh, that's it - source "sensor".
    If not, we return (None, None, None) and the thermostat pauses the heating.
    """
    reading = latest()
    if reading and reading["age"] <= MAX_AGE_SECONDS:
        return reading["temp"], "sensor", round(reading["age"])
    return None, None, None


if __name__ == "__main__":
    print("Sensor key:", sensor_key())
    print("Put this in firmware/room_sensor/secrets.h as SENSOR_KEY.")
