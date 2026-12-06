"""
The thermostat - the brain of Heating Hub.

It runs as its own program, separate from the web app:
    python thermostat.py

The web app is only the remote control. If the web app stops or is updated,
the thermostat carries on looking after the heating.

Every 30 seconds it:
  1. reads the room temperature (from the room sensor) and the target
  2. decides: heat or not
  3. switches the Shelly relay at the boiler on or off
     (and writes its status to a file, so the app can show it)
  4. checks the alerts (too cold? sensor stopped?) and sends them to the iPhones
"""

import json
import math
import os
import signal
import time

import alerts
import boiler
import push
import room
import settings

# ---------------------------------------------------------------
# Settings (you can change them with environment variables)
# ---------------------------------------------------------------

CHECK_SECONDS = float(os.environ.get("CHECK_SECONDS", "30"))      # how often to check

# Hysteresis: start heating a bit BELOW the target, stop a bit ABOVE it.
# Without this gap, the boiler would switch on and off every few seconds
# when the room is right at the target.
ON_BELOW = 0.3      # start heating when the room is 0.3 °C under the target
OFF_ABOVE = 0.2     # stop heating when the room is 0.2 °C over the target

# Short cycling (switching on and off too often) wears out a boiler.
# So once it switches, it stays that way for at least these minutes.
MIN_ON_MINUTES = float(os.environ.get("MIN_ON_MINUTES", "5"))
MIN_OFF_MINUTES = float(os.environ.get("MIN_OFF_MINUTES", "5"))

STATUS_FILE = os.path.join(os.path.dirname(__file__), "thermostat_status.json")


# ---------------------------------------------------------------
# The decision - the heart of the thermostat
# ---------------------------------------------------------------

def decide(room_temp, target, heating, minutes_since_switch):
    """
    Should the boiler heat? Returns (heat, reason).

    This function only does sums: it doesn't talk to the boiler or read files.
    That makes it easy to test (see test_thermostat.py).
    """
    if room_temp is None:
        return False, "No room temperature - heating paused"

    start_at = target - ON_BELOW
    stop_at = target + OFF_ABOVE

    if heating:
        if room_temp < stop_at:
            return True, f"Heating until {stop_at:.1f}°C"
        if minutes_since_switch < MIN_ON_MINUTES:
            wait = math.ceil(MIN_ON_MINUTES - minutes_since_switch)
            return True, f"Warm enough - stopping in {wait} min (protects the boiler)"
        return False, f"Idle - heats again below {start_at:.1f}°C"

    if room_temp > start_at:
        return False, f"Idle - heats again below {start_at:.1f}°C"
    if minutes_since_switch < MIN_OFF_MINUTES:
        wait = math.ceil(MIN_OFF_MINUTES - minutes_since_switch)
        return False, f"Too cold - starting in {wait} min (protects the boiler)"
    return True, f"Heating until {stop_at:.1f}°C"


# ---------------------------------------------------------------
# The status file - how the web app knows what the thermostat is doing
# ---------------------------------------------------------------

def write_status(heating, reason, room_temp, target):
    status = {
        "heating": heating,
        "reason": reason,
        "room_temp": room_temp,
        "target_temp": target,
        "updated": time.time(),      # seconds since 1970 - easy to compare
    }
    temp_file = STATUS_FILE + ".tmp"
    with open(temp_file, "w", encoding="utf-8") as file:
        json.dump(status, file, indent=2)
    os.replace(temp_file, STATUS_FILE)


def read_status(max_age_seconds=120):
    """
    Used by the web app. Returns the thermostat's status, with "running": False
    if the file is missing or old (that means the thermostat has stopped).
    """
    try:
        with open(STATUS_FILE, encoding="utf-8") as file:
            status = json.load(file)
    except (FileNotFoundError, ValueError):
        return {"running": False, "reason": "Thermostat is not running"}

    if time.time() - status.get("updated", 0) > max_age_seconds:
        return {"running": False, "reason": "Thermostat is not running"}
    status["running"] = True
    return status


# ---------------------------------------------------------------
# The main loop
# ---------------------------------------------------------------

def stop_cleanly(_signal_number, _frame):
    """
    When the server stops the thermostat service, it sends a "please stop" signal (SIGTERM).
    We turn it into the same thing as Ctrl+C, so both go through the same clean stop below.
    """
    raise KeyboardInterrupt


def main():
    signal.signal(signal.SIGTERM, stop_cleanly)
    print(f"Thermostat running. Checking every {CHECK_SECONDS:g} s. Press Ctrl+C to stop.")
    heating = None                 # we don't know yet; we ask the Shelly first
    last_switch = -math.inf        # long ago, so the first decision can happen at once
    alert_state = alerts.new_state()

    try:
        while True:
            target = settings.get_target()
            room_temp, _source, _age = room.current()      # from the room sensor, or None
            status = boiler.get_status()                    # from the Shelly, or None

            if status is None:
                write_status(bool(heating), "Can't reach the Shelly relay", room_temp, target)
            else:
                if heating is None:
                    heating = status["heating_active"]       # start from what the relay is doing now

                minutes = (time.monotonic() - last_switch) / 60
                heat, reason = decide(room_temp, target, heating, minutes)

                if heat != heating:
                    heating = heat
                    last_switch = time.monotonic()
                    word = "ON" if heating else "OFF"
                    print(f"{time.strftime('%H:%M:%S')}  Heating {word}  (room {room_temp}, target {target})")

                # We send the command every time, not only when it changes.
                # Each "ON" restarts the Shelly's 10-minute safety timer (see boiler.py).
                if not boiler.set_heating(heating):
                    reason += " (couldn't reach the Shelly)"
                write_status(heating, reason, room_temp, target)

            # Alerts: is the living room too cold, or has the sensor stopped?
            # (Checked even when the Shelly can't be reached - that is when they matter most.)
            messages, alert_state = alerts.check(
                room_temp, settings.get_alert_low(), target, alert_state, time.time())
            for message in messages:
                sent = push.send(message)
                print(f"{time.strftime('%H:%M:%S')}  Alert: {message['title']} (sent to {sent} iPhones)")

            time.sleep(CHECK_SECONDS)

    except KeyboardInterrupt:
        # A clean stop (Ctrl+C, or the server stopping the service).
        # Safer to stop heating than to leave it on with nobody watching.
        # The Salus stays fitted as the backup, so the house can't get too cold.
        boiler.set_heating(False)
        write_status(False, "Thermostat stopped", None, None)
        print("\nThermostat stopped. Heating switched off; the Salus backup takes over.")


if __name__ == "__main__":
    main()
