"""
Heating Hub - the web app we open on our iPhones.

Web addresses:
    GET  /login               -> the login page
    POST /login               -> check username and password
    POST /logout              -> log out
    GET  /                    -> the app (needs login)
    GET  /api/status          -> fresh values as JSON (needs login)
    POST /api/target          -> the ring was turned, e.g. {"target": 21.5} (needs login)
    POST /api/override/cancel -> "Back to schedule" (needs login)
    GET  /api/schedule        -> the daily schedule (needs login)
    POST /api/schedule        -> save a new schedule (needs login)
    POST /api/room            -> the room sensor sends the temperature (needs the sensor key)
    POST /api/alerts          -> save the alert temperature, e.g. {"alert_low": 16} (needs login)
    GET  /api/push/key        -> the server's public key, for signing up an iPhone (needs login)
    POST /api/push/subscribe  -> sign this iPhone up for alerts (needs login)
    POST /api/push/unsubscribe-> stop alerts on this iPhone (needs login)
    POST /api/push/test       -> send a test alert to my iPhones (needs login)
    GET  /sw.js               -> the service worker, which shows alerts on the iPhone

Muse bridge (needs the MUSE_BRIDGE_TOKEN bearer token, not a login):
    GET  /api/muse/status
    POST /api/muse/target
    POST /api/muse/override/cancel
    GET  /api/muse/schedule
    POST /api/muse/schedule
    POST /api/muse/alerts

How to run it:
    pip install -r requirements.txt
    python add_user.py      (once, for each person)
    python app.py           (the remote control)
    python thermostat.py    (in its own window - the brain)
and, until the real Shelly and sensor are fitted, the fake house (fake_house/fake_house.py).
Then open http://localhost:5000
"""

import mimetypes
import os
import secrets
from datetime import datetime, timedelta
from functools import wraps

from flask import Flask, jsonify, redirect, render_template, request, send_from_directory, session, url_for

import boiler
import push
import room
import settings
import thermostat
import users

# If the thermostat hasn't written its status for this long, we say it has stopped.
THERMOSTAT_STALE_SECONDS = float(os.environ.get("THERMOSTAT_STALE_SECONDS", "120"))

# Tell Flask what a .webmanifest file is, so phones accept it as the app's manifest.
mimetypes.add_type("application/manifest+json", ".webmanifest")

app = Flask(__name__)


# ---------------------------------------------------------------
# Login settings
# ---------------------------------------------------------------

def load_secret_key():
    """
    Flask signs the login cookie with a secret key, so nobody can fake one.
    We make a random key the first time and keep it in secret_key.txt (not in GitHub),
    so you stay logged in when the app restarts.
    """
    key_file = os.path.join(os.path.dirname(__file__), "secret_key.txt")
    try:
        with open(key_file, encoding="utf-8") as file:
            return file.read().strip()
    except FileNotFoundError:
        key = secrets.token_hex(32)
        with open(key_file, "w", encoding="utf-8") as file:
            file.write(key)
        return key


app.secret_key = load_secret_key()
room.sensor_key()      # make the room sensor's key now (first run only), so it's ready for the sensor
app.config["PERMANENT_SESSION_LIFETIME"] = timedelta(days=90)   # stay logged in on the iPhone
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"     # other websites can't use your login
# Once it runs on https (your own web address), set HTTPS=1 so the cookie is only sent over https.
app.config["SESSION_COOKIE_SECURE"] = os.environ.get("HTTPS") == "1"


def login_required(view):
    """Put @login_required above a page to make it need a login."""
    @wraps(view)
    def check(*args, **kwargs):
        if users.get_name(session.get("user")) is None:
            if request.path.startswith("/api/"):
                return jsonify({"message": "Please log in"}), 401   # the page's code handles this
            return redirect(url_for("login"))
        return view(*args, **kwargs)
    return check


def json_body():
    """The JSON the phone sent, or an empty dictionary if it sent something else."""
    data = request.get_json(silent=True)
    return data if isinstance(data, dict) else {}


# ---------------------------------------------------------------
# Muse bridge
# ---------------------------------------------------------------

# The bridge is deliberately separate from the iPhone login. It is off unless
# the home server has a long token in its environment; there is no default.
MUSE_BRIDGE_MIN_TOKEN_LENGTH = 32


def muse_bridge_required(view):
    """Require Authorization: Bearer <MUSE_BRIDGE_TOKEN> for Muse routes."""
    @wraps(view)
    def check(*args, **kwargs):
        expected = os.environ.get("MUSE_BRIDGE_TOKEN", "")
        if len(expected) < MUSE_BRIDGE_MIN_TOKEN_LENGTH:
            return jsonify({"message": "Muse bridge is not configured"}), 503

        scheme, separator, given = request.headers.get("Authorization", "").partition(" ")
        if scheme.lower() != "bearer" or not separator or not given:
            return jsonify({"message": "Unauthorized"}), 401
        if not secrets.compare_digest(given.encode("utf-8"), expected.encode("utf-8")):
            return jsonify({"message": "Unauthorized"}), 401
        return view(*args, **kwargs)
    return check


@app.after_request
def muse_bridge_no_store(response):
    """Bridge responses contain live home status; never let caches keep them."""
    if request.path.startswith("/api/muse/"):
        response.headers["Cache-Control"] = "no-store"
    return response


# ---------------------------------------------------------------
# Login and logout
# ---------------------------------------------------------------

@app.get("/login")
def login():
    if users.get_name(session.get("user")):
        return redirect(url_for("home"))       # already logged in
    return render_template("login.html", error=None, no_users=not users.any_users())


@app.post("/login")
def login_submit():
    user, error = users.check_login(request.form.get("username"), request.form.get("password"))
    if user is None:
        return render_template("login.html", error=error, no_users=not users.any_users()), 401

    session.clear()
    session["user"] = user["username"]
    session.permanent = True                   # keep the login for 90 days
    return redirect(url_for("home"))


@app.post("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


# ---------------------------------------------------------------
# The app
# ---------------------------------------------------------------

@app.get("/")
@login_required
def home():
    return render_template("index.html", user_name=users.get_name(session["user"]))


def status_data():
    now = datetime.now().strftime("%H:%M:%S")
    target = settings.get_target_info()
    thermo = thermostat.read_status(THERMOSTAT_STALE_SECONDS)
    relay = boiler.get_status()              # the Shelly: is the heating switched on?

    data = {
        "online": relay is not None,         # False = the Shelly can't be reached
        "heating_active": bool(relay and relay["heating_active"]),
    }

    # The room temperature comes from the room sensor (the D1 mini), not from the Shelly
    room_temp, room_source, room_age = room.current()
    data["room_temp"] = room_temp
    data["room_source"] = room_source       # "sensor", or None if there is no fresh reading
    data["room_age"] = room_age             # seconds since the sensor's last reading

    data["target_temp"] = target["temp"]
    data["override_until"] = target["override_until"]     # e.g. "22:30", or None
    data["next_time"] = target["next_time"]
    data["next_temp"] = target["next_temp"]
    data["alert_low"] = settings.get_alert_low()
    data["time"] = now
    data["thermostat_running"] = thermo["running"]
    data["thermostat_reason"] = thermo["reason"]
    return data


@app.get("/api/status")
@login_required
def status():
    return jsonify(status_data())


@app.post("/api/target")
@login_required
def change_target():
    try:
        temp, until = settings.set_target(json_body().get("target"))
    except ValueError as error:
        return jsonify({"message": str(error)}), 400
    return jsonify({"target": temp, "until": until.strftime("%H:%M") if until else None})


@app.post("/api/override/cancel")
@login_required
def cancel_override():
    settings.cancel_override()
    return jsonify({"target": settings.get_target()})


@app.get("/api/schedule")
@login_required
def get_schedule():
    return jsonify({"schedule": settings.get_schedule()})


@app.post("/api/schedule")
@login_required
def save_schedule():
    try:
        schedule = settings.set_schedule(json_body().get("schedule"))
    except ValueError as error:
        return jsonify({"message": str(error)}), 400
    return jsonify({"schedule": schedule})


# ---------------------------------------------------------------
# Muse bridge routes
#
# These reuse exactly the same settings validation as the iPhone routes.
# The bearer token does not create a login session and cannot be used on
# the normal /api/... routes.
# ---------------------------------------------------------------

@app.get("/api/muse/status")
@muse_bridge_required
def muse_status():
    return jsonify(status_data())


@app.post("/api/muse/target")
@muse_bridge_required
def muse_change_target():
    try:
        temp, until = settings.set_target(json_body().get("target"))
    except ValueError as error:
        return jsonify({"message": str(error)}), 400
    return jsonify({"target": temp, "until": until.strftime("%H:%M") if until else None})


@app.post("/api/muse/override/cancel")
@muse_bridge_required
def muse_cancel_override():
    settings.cancel_override()
    return jsonify({"target": settings.get_target()})


@app.get("/api/muse/schedule")
@muse_bridge_required
def muse_get_schedule():
    return jsonify({"schedule": settings.get_schedule()})


@app.post("/api/muse/schedule")
@muse_bridge_required
def muse_save_schedule():
    try:
        schedule = settings.set_schedule(json_body().get("schedule"))
    except ValueError as error:
        return jsonify({"message": str(error)}), 400
    return jsonify({"schedule": schedule})


@app.post("/api/muse/alerts")
@muse_bridge_required
def muse_save_alerts():
    try:
        alert_low = settings.set_alert_low(json_body().get("alert_low"))
    except ValueError as error:
        return jsonify({"message": str(error)}), 400
    return jsonify({"alert_low": alert_low})


# ---------------------------------------------------------------
# Alerts on the iPhones
# ---------------------------------------------------------------

@app.post("/api/alerts")
@login_required
def save_alerts():
    try:
        alert_low = settings.set_alert_low(json_body().get("alert_low"))
    except ValueError as error:
        return jsonify({"message": str(error)}), 400
    return jsonify({"alert_low": alert_low})


@app.get("/api/push/key")
@login_required
def push_key():
    return jsonify({"key": push.public_key()})


@app.post("/api/push/subscribe")
@login_required
def push_subscribe():
    try:
        push.add(session["user"], json_body().get("subscription"))
    except ValueError as error:
        return jsonify({"message": str(error)}), 400
    return jsonify({"message": "OK"})


@app.post("/api/push/unsubscribe")
@login_required
def push_unsubscribe():
    endpoint = json_body().get("endpoint")
    if endpoint:
        push.remove(endpoint)
    return jsonify({"message": "OK"})


@app.post("/api/push/test")
@login_required
def push_test():
    name = users.get_name(session["user"])
    sent = push.send({
        "title": "Heating Hub test",
        "body": f"Alerts work on this iPhone, {name}.",
        "tag": "test",
    }, user=session["user"])
    if sent == 0:
        return jsonify({"message": "Couldn't send - turn alerts off and on again"}), 502
    return jsonify({"sent": sent})


# The service worker must come from the top of the site ("/sw.js", not "/static/sw.js"),
# so it is allowed to look after the whole app. It's only code, so no login is needed.
@app.get("/sw.js")
def service_worker():
    reply = send_from_directory(app.static_folder, "sw.js", mimetype="application/javascript")
    reply.headers["Cache-Control"] = "no-cache"      # so the iPhone always gets the newest version
    return reply


# ---------------------------------------------------------------
# The room sensor
# ---------------------------------------------------------------

# The room sensor has no login. It proves who it is with its key instead.
@app.post("/api/room")
def room_reading():
    if not room.key_ok(request.headers.get("X-Sensor-Key")):
        return jsonify({"message": "Wrong sensor key"}), 401
    data = json_body()
    try:
        temp = room.save_reading(data.get("temp"), data.get("sensor"))
    except ValueError as error:
        return jsonify({"message": str(error)}), 400
    return jsonify({"message": "OK", "temp": temp})


if __name__ == "__main__":
    # host 0.0.0.0 lets your iPhone reach it on the same Wi-Fi.
    app.run(host="0.0.0.0", port=5000)
