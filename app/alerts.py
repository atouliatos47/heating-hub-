"""
Alerts - decide when to tell both iPhones that something needs attention.

  1. The living room is too cold (below the alert temperature, e.g. 16 °C)
  2. The room sensor stopped sending - then we can't see the temperature at all

Each alert is sent once when it starts, again every hour while it lasts,
and an "all good" message is sent when it is over. No spam.

The thermostat calls check() every 30 seconds. This file only decides;
push.py does the sending. Keeping them apart makes the decisions easy to test.
"""

REMIND_MINUTES = 60      # while a problem lasts, remind every hour
WARM_AGAIN_GAP = 0.5     # must be 0.5 °C above the alert temperature before "warm again"
                         # (the same gap idea as the thermostat - stops on/off/on/off messages)


def new_state():
    """What the alerts remember between checks."""
    return {
        "cold_since": None, "cold_last_sent": None,       # living room too cold
        "blind_since": None, "blind_last_sent": None,     # no room temperature
    }


def check(room_temp, alert_low, target, state, now):
    """
    Look at the room temperature and decide which messages to send.
    Returns (messages, new_state). Each message is {"title", "body", "tag"}.
    "now" is the time in seconds - passed in, so the tests can pretend any time.
    """
    state = dict(state)            # a copy - we never change the one we were given
    messages = []
    remind = REMIND_MINUTES * 60

    # ---------- 1. No room temperature at all ----------
    if room_temp is None:
        if state["blind_since"] is None:
            state["blind_since"] = state["blind_last_sent"] = now
            messages.append({
                "title": "Room sensor stopped",
                "body": "Heating Hub can't see the living room temperature. "
                        "Heating is paused - the Salus backup takes over.",
                "tag": "sensor",
            })
        elif now - state["blind_last_sent"] >= remind:
            state["blind_last_sent"] = now
            messages.append({
                "title": "Room sensor still not sending",
                "body": "Check the sensor's power and Wi-Fi. The Salus backup is in charge.",
                "tag": "sensor",
            })
        return messages, state       # we can't judge "cold" without a temperature

    if state["blind_since"] is not None:
        state["blind_since"] = state["blind_last_sent"] = None
        messages.append({
            "title": "Room sensor is back",
            "body": f"Living room {room_temp:.1f}°C. Heating Hub is in charge again.",
            "tag": "sensor",
        })

    # ---------- 2. Too cold ----------
    if room_temp < alert_low:
        if state["cold_since"] is None:
            state["cold_since"] = state["cold_last_sent"] = now
            messages.append({
                "title": "Living room is cold",
                "body": f"{room_temp:.1f}°C - below your alert temperature of {alert_low:.1f}°C. "
                        f"The heating is aiming for {target:.1f}°C.",
                "tag": "cold",
            })
        elif now - state["cold_last_sent"] >= remind:
            state["cold_last_sent"] = now
            minutes = round((now - state["cold_since"]) / 60)
            messages.append({
                "title": "Living room still cold",
                "body": f"{room_temp:.1f}°C for {minutes} minutes. Is the boiler working?",
                "tag": "cold",
            })
    elif state["cold_since"] is not None and room_temp >= alert_low + WARM_AGAIN_GAP:
        state["cold_since"] = state["cold_last_sent"] = None
        messages.append({
            "title": "Living room warm again",
            "body": f"{room_temp:.1f}°C. All good.",
            "tag": "cold",
        })

    return messages, state
