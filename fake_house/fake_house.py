"""
Fake house for Heating Hub.

It pretends to be the two bits of hardware, so we can test the whole app
before anything is fitted:

  1. The Shelly relay at the boiler. It answers the same commands as the real
     Shelly 1 Gen3, so the app can't tell the difference:
         GET /rpc/Switch.Set?id=0&on=true&toggle_after=600   -> heat ON, with a safety timer
         GET /rpc/Switch.Set?id=0&on=false                   -> heat OFF
         GET /rpc/Switch.GetStatus?id=0                      -> is it on?

  2. The room sensor (the D1 mini). Every 30 seconds it sends the living room
     temperature to the app, the same way the real sensor will:
         POST http://localhost:5000/api/room   {"temp": 20.4, "sensor": "fake"}
         with the header X-Sensor-Key (read from app/sensor_key.txt)

In between them is a pretend living room: it warms up while the relay is ON
(the boiler is heating the radiators) and cools down while it is OFF.

How to run it:
    pip install -r requirements.txt
    python fake_house.py
Start app.py first - it makes the sensor key the first time it runs.

Handy for testing:
    http://localhost:5001/                      -> what the fake house is doing
    http://localhost:5001/fake/sensor?on=false  -> pretend the sensor broke
    http://localhost:5001/fake/sensor?on=true   -> mend it again
"""

import os
import threading
import time

import requests
from flask import Flask, jsonify, request

app = Flask(__name__)


# ---------------------------------------------------------------
# Settings
# ---------------------------------------------------------------

# Makes the pretend room warm up and cool down faster than real life,
# so you don't wait an hour to see a change. 1 = real speed, 10 = ten times faster.
# (Only the room is faster. The Shelly's safety timer runs in real seconds, like the real one.)
SPEED = float(os.environ.get("FAKE_SPEED", "10"))

OUTDOOR_TEMP = 5.0      # °C, a cold December day
RADIATOR_TEMP = 70.0    # how hot the boiler makes the radiators (set on the boiler's own dial)

# Where the app is, and where its sensor key is kept.
APP_URL = os.environ.get("APP_URL", "http://localhost:5000")
KEY_FILE = os.path.join(os.path.dirname(__file__), "..", "app", "sensor_key.txt")
SENSOR_SECONDS = float(os.environ.get("FAKE_SENSOR_SECONDS", "30"))   # like the real sensor


# ---------------------------------------------------------------
# The fake world
# ---------------------------------------------------------------

relay = {
    "output": False,        # False = open = no heat, True = closed = heat
    "timer_ends": None,     # when the safety timer will flip it back (time.time()), or None
    "timer_started_at": None,
    "timer_duration": None,
    "source": "init",
}

world = {
    "room": 19.5,           # living room °C - the same as the Salus showed this morning
    "radiators": 19.5,      # radiator water °C
    "last_update": time.time(),
}

sensor_working = True

# Flask can answer two requests at the same time, and the sensor runs in its own thread.
# The lock makes sure only one of them changes the fake world at a time.
lock = threading.Lock()


def simulate_until(when):
    """Move the pretend room forward in time, up to 'when'."""
    minutes = (when - world["last_update"]) / 60 * SPEED
    world["last_update"] = when
    minutes = min(minutes, 24 * 60)     # if nobody asked for a long time, just do the last day

    # Small 1-minute steps, like frames in a video. One big jump gives silly answers.
    while minutes > 0:
        step = min(minutes, 1.0)
        minutes -= step

        # Radiators: heat up fast while the boiler heats, cool slowly when it stops.
        if relay["output"]:
            world["radiators"] += (RADIATOR_TEMP - world["radiators"]) * 0.3 * step
        else:
            world["radiators"] += (world["room"] - world["radiators"]) * 0.05 * step

        # Room: the radiators add heat, the cold outside takes heat away.
        gain = (world["radiators"] - world["room"]) * 0.002 * step
        loss = (world["room"] - OUTDOOR_TEMP) * 0.001 * step
        world["room"] += gain - loss


def catch_up():
    """Bring the fake world up to now - including the safety timer running out."""
    now = time.time()
    ends = relay["timer_ends"]
    if ends is not None and ends <= now:
        simulate_until(ends)                    # the room up to the moment the timer ran out...
        relay["output"] = not relay["output"]   # ...then the Shelly flips itself back
        relay["source"] = "timer"
        clear_timer()
        print(f"{time.strftime('%H:%M:%S')}  Safety timer ran out - relay switched itself "
              f"{'ON' if relay['output'] else 'OFF'}")
    simulate_until(now)


def clear_timer():
    relay["timer_ends"] = relay["timer_started_at"] = relay["timer_duration"] = None


# ---------------------------------------------------------------
# The fake Shelly
# ---------------------------------------------------------------

def shelly_error(message):
    """The real Shelly answers a bad command with an error code and a message."""
    return jsonify({"code": -103, "message": message}), 400


@app.get("/rpc/Switch.Set")
def switch_set():
    if request.args.get("id") != "0":
        return shelly_error("Argument 'id' must be 0 (the Shelly 1 has one switch)")
    on = request.args.get("on", "").lower()
    if on not in ("true", "false"):
        return shelly_error("Argument 'on' must be true or false")

    toggle_after = request.args.get("toggle_after")
    if toggle_after is not None:
        try:
            toggle_after = float(toggle_after)
        except ValueError:
            return shelly_error("Argument 'toggle_after' must be a number")
        if toggle_after <= 0:
            return shelly_error("Argument 'toggle_after' must be more than 0")

    with lock:
        catch_up()
        was_on = relay["output"]
        relay["output"] = on == "true"
        relay["source"] = "HTTP_in"

        # Every command cancels the old timer. If this one has toggle_after, a new timer starts.
        # (We think the real Shelly works like this too - to check on the real one.)
        clear_timer()
        if toggle_after is not None:
            now = time.time()
            relay["timer_started_at"] = round(now, 2)
            relay["timer_duration"] = toggle_after
            relay["timer_ends"] = now + toggle_after

    if was_on != relay["output"]:
        print(f"{time.strftime('%H:%M:%S')}  Relay {'ON  - boiler heating' if relay['output'] else 'OFF - boiler stopped'}")
    return jsonify({"was_on": was_on})


@app.get("/rpc/Switch.GetStatus")
def switch_get_status():
    if request.args.get("id") != "0":
        return shelly_error("Argument 'id' must be 0 (the Shelly 1 has one switch)")
    with lock:
        catch_up()
        status = {
            "id": 0,
            "source": relay["source"],
            "output": relay["output"],
            "temperature": {"tC": 41.2, "tF": 106.2},    # the Shelly's own chip temperature
        }
        if relay["timer_ends"] is not None:            # the real Shelly only shows these while a timer runs
            status["timer_started_at"] = relay["timer_started_at"]
            status["timer_duration"] = relay["timer_duration"]
    return jsonify(status)


# ---------------------------------------------------------------
# The fake room sensor
# ---------------------------------------------------------------

def read_key():
    try:
        with open(KEY_FILE, encoding="utf-8") as file:
            return file.read().strip()
    except FileNotFoundError:
        return None


def sensor_loop():
    """Every 30 seconds, send the room temperature to the app - like the D1 mini will."""
    while True:
        if sensor_working:
            with lock:
                catch_up()
                temp = round(world["room"], 1)
            key = read_key()
            if key is None:
                print("Sensor: no sensor key yet - start app.py once, then I'll find it.")
            else:
                try:
                    reply = requests.post(f"{APP_URL}/api/room", json={"temp": temp, "sensor": "fake"},
                                          headers={"X-Sensor-Key": key}, timeout=3)
                    if reply.status_code != 200:
                        print(f"Sensor: the app said {reply.status_code} {reply.text.strip()}")
                except requests.RequestException:
                    print(f"Sensor: can't reach the app at {APP_URL} (is app.py running?)")
        time.sleep(SENSOR_SECONDS)


# ---------------------------------------------------------------
# Pages for us (not part of the real hardware)
# ---------------------------------------------------------------

@app.get("/")
def home():
    with lock:
        catch_up()
        timer_left = None
        if relay["timer_ends"] is not None:
            timer_left = round(relay["timer_ends"] - time.time())
        return jsonify({
            "fake_house": "running",
            "speed": SPEED,
            "relay": "ON (heating)" if relay["output"] else "OFF",
            "safety_timer_seconds_left": timer_left,
            "room": round(world["room"], 2),
            "radiators": round(world["radiators"], 1),
            "sensor": "working" if sensor_working else "broken",
        })


@app.get("/fake/sensor")
def fake_sensor():
    global sensor_working
    sensor_working = request.args.get("on", "true").lower() != "false"
    return jsonify({"sensor": "working" if sensor_working else "broken"})


if __name__ == "__main__":
    print(f"Fake house running. Room x{SPEED} speed. Sending the room temperature to {APP_URL}")
    threading.Thread(target=sensor_loop, daemon=True).start()
    # host 0.0.0.0 lets other devices at home (like your phone) reach it.
    app.run(host="0.0.0.0", port=5001)
