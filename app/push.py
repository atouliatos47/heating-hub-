"""
Sends notifications to our iPhones, using Web Push.

How it works:
  1. On each iPhone, in the installed app, you tap "Turn on alerts".
     The iPhone asks Apple for a private "address" for this app on this phone
     (a subscription), and the app sends that address to our server.
  2. We keep those addresses in push_subscriptions.json (not in GitHub).
  3. To send an alert, we post the message to each address. Apple delivers it.

Our server proves who it is to Apple with a pair of keys (called VAPID keys).
They are made the first time and kept in vapid_private.pem (not in GitHub).
"""

import json
import os
import threading
import time

from cryptography.hazmat.primitives import serialization
from py_vapid import Vapid, b64urlencode
from pywebpush import WebPushException, webpush

HERE = os.path.dirname(__file__)
SUBSCRIPTIONS_FILE = os.path.join(HERE, "push_subscriptions.json")
VAPID_KEY_FILE = os.path.join(HERE, "vapid_private.pem")

# Apple wants a way to contact whoever runs the server. Any email address of yours works.
VAPID_EMAIL = os.environ.get("VAPID_EMAIL", "mailto:you@example.com")

_lock = threading.Lock()


# ---------------------------------------------------------------
# The server's keys
# ---------------------------------------------------------------

def _vapid():
    """Load the server's keys, or make them the first time."""
    if os.path.exists(VAPID_KEY_FILE):
        return Vapid.from_file(VAPID_KEY_FILE)
    vapid = Vapid()
    vapid.generate_keys()
    vapid.save_key(VAPID_KEY_FILE)
    return vapid


def public_key():
    """The public half of the keys, in the form the iPhone needs when it subscribes."""
    raw = _vapid().public_key.public_bytes(
        serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
    return b64urlencode(raw)


# ---------------------------------------------------------------
# The list of iPhones (subscriptions)
# ---------------------------------------------------------------

def _load():
    try:
        with open(SUBSCRIPTIONS_FILE, encoding="utf-8") as file:
            return json.load(file)
    except (FileNotFoundError, ValueError):
        return []


def _save(subscriptions):
    temp_file = SUBSCRIPTIONS_FILE + ".tmp"
    with open(temp_file, "w", encoding="utf-8") as file:
        json.dump(subscriptions, file, indent=2)
    os.replace(temp_file, SUBSCRIPTIONS_FILE)


def check_subscription(subscription):
    """Make sure it looks like a real one. Raises ValueError if not."""
    if not isinstance(subscription, dict):
        raise ValueError("Missing subscription")
    endpoint = subscription.get("endpoint")
    keys = subscription.get("keys") or {}
    # Real push addresses always start with https://. Refusing anything else means
    # nobody can trick our server into sending messages to some other machine.
    if not isinstance(endpoint, str) or not endpoint.startswith("https://"):
        raise ValueError("Not a push address")
    if not keys.get("p256dh") or not keys.get("auth"):
        raise ValueError("The subscription has no keys")
    return {"endpoint": endpoint, "keys": {"p256dh": keys["p256dh"], "auth": keys["auth"]}}


def add(user, subscription):
    """Remember this iPhone for this user (replacing it if we already had it)."""
    subscription = check_subscription(subscription)
    with _lock:
        subs = [s for s in _load() if s["subscription"]["endpoint"] != subscription["endpoint"]]
        subs.append({"user": user, "subscription": subscription, "added": time.time()})
        _save(subs)


def remove(endpoint):
    with _lock:
        _save([s for s in _load() if s["subscription"]["endpoint"] != endpoint])


def count(user=None):
    return len([s for s in _load() if user is None or s["user"] == user])


# ---------------------------------------------------------------
# Sending
# ---------------------------------------------------------------

def send(message, user=None):
    """
    Send a message to every iPhone (or only to one user's iPhones).
    Returns how many got it. It never raises an error: an alert that fails
    must never stop the thermostat.
    """
    sent = 0
    for sub in _load():
        if user is not None and sub["user"] != user:
            continue
        try:
            webpush(
                subscription_info=sub["subscription"],
                data=json.dumps(message),
                vapid_private_key=VAPID_KEY_FILE,
                vapid_claims={"sub": VAPID_EMAIL},
                ttl=3600,                          # if the phone is off, try for up to an hour
                headers={"Urgency": "high"},
                timeout=10,
            )
            sent += 1
        except WebPushException as error:
            status = error.response.status_code if error.response is not None else None
            if status in (404, 410):
                # 404/410 = this iPhone has turned alerts off, or the app was removed. Forget it.
                remove(sub["subscription"]["endpoint"])
                print(f"Removed an old subscription for {sub['user']}")
            else:
                print(f"Couldn't send to {sub['user']}'s iPhone: {error}")
        except Exception as error:                  # no internet, etc.
            print(f"Couldn't send to {sub['user']}'s iPhone: {error}")
    return sent


if __name__ == "__main__":
    _vapid()
    print("Keys ready. iPhones signed up for alerts:", count())
