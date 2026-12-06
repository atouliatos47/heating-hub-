"""
Talks to the boiler through the Shelly relay.

The Shelly sits in a small box next to the fused spur. Its switch is wired to the
boiler's thermostat terminals (Ls and Lr):
    switch ON  = "please heat"
    switch OFF = "stop heating"
The boiler stays powered all the time and does everything else itself.

This is the only file that knows how to reach the boiler. Today it talks to the
fake house (fake_house/fake_house.py). When the real Shelly is fitted, we only
change SHELLY_URL - nothing else in the app needs to change.
"""

import os

import requests
from requests.auth import HTTPDigestAuth

# Where the Shelly lives on the home Wi-Fi. The fake house runs on port 5001.
SHELLY_URL = os.environ.get("SHELLY_URL", "http://localhost:5001")

# If you set a password for the Shelly in its app, put it in this environment variable.
# (The Shelly's username is always "admin".)
SHELLY_PASSWORD = os.environ.get("SHELLY_PASSWORD", "")

# How long to wait for an answer before giving up (seconds).
TIMEOUT = 3

# Safety: every "heat ON" also tells the Shelly to switch itself OFF after this many seconds.
# The thermostat repeats "ON" every 30 seconds while it wants heat, so normally this never
# runs out. But if the server or the Wi-Fi dies, the Shelly turns the heating off by itself
# within 10 minutes - and the Salus backup takes over.
AUTO_OFF_SECONDS = float(os.environ.get("AUTO_OFF_SECONDS", "600"))


def _call(method, **params):
    """Send one command to the Shelly. Returns its answer (a dictionary), or None if it failed."""
    auth = HTTPDigestAuth("admin", SHELLY_PASSWORD) if SHELLY_PASSWORD else None
    try:
        reply = requests.get(f"{SHELLY_URL}/rpc/{method}", params=params, auth=auth, timeout=TIMEOUT)
        reply.raise_for_status()           # turns an error page (like 401 or 500) into an exception
        return reply.json()
    except (requests.RequestException, ValueError):
        # No answer, an error page, or something that isn't JSON.
        return None


def get_status():
    """
    Is the heating switched on right now?
    Returns {"heating_active": True or False}, or None if the Shelly can't be reached.
    """
    answer = _call("Switch.GetStatus", id=0)
    if answer is None or "output" not in answer:
        return None
    return {"heating_active": bool(answer["output"])}


def set_heating(on):
    """Switch the heating on or off. Returns True if the Shelly said OK."""
    if on:
        answer = _call("Switch.Set", id=0, on="true", toggle_after=int(AUTO_OFF_SECONDS))
    else:
        answer = _call("Switch.Set", id=0, on="false")
    return answer is not None
