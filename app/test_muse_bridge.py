"""
Tests for the secure Muse bridge.

Run them with:
    python test_muse_bridge.py

The token below is a made-up test value, never a real server token.
"""

import os
import tempfile

import app as hub
import settings

TEST_TOKEN = "test-only-muse-bridge-token-1234567890"
AUTH = {"Authorization": f"Bearer {TEST_TOKEN}"}

# Keep every write in a temporary settings file, never the server's real one.
_temp_dir = tempfile.TemporaryDirectory()
settings.SETTINGS_FILE = os.path.join(_temp_dir.name, "settings.json")

# The bridge test does not need a boiler, thermostat process or room sensor.
hub.boiler.get_status = lambda: {"heating_active": True}
hub.thermostat.read_status = lambda _stale: {"running": True, "reason": "Heating"}
hub.room.current = lambda: (19.5, "sensor", 12)

client = hub.app.test_client()


def check(name, condition, detail=""):
    assert condition, f"FAILED: {name} {detail}"
    print(f"ok  {name}")


# Fail closed when the server token is missing or too short.
os.environ.pop("MUSE_BRIDGE_TOKEN", None)
response = client.get("/api/muse/status", headers=AUTH)
check("missing server token -> 503", response.status_code == 503, response.status_code)

os.environ["MUSE_BRIDGE_TOKEN"] = "too-short"
response = client.get("/api/muse/status", headers={"Authorization": "Bearer too-short"})
check("short server token -> 503", response.status_code == 503, response.status_code)

# Wrong or missing credentials are refused without revealing which part failed.
os.environ["MUSE_BRIDGE_TOKEN"] = TEST_TOKEN
response = client.get("/api/muse/status")
check("no bearer token -> 401", response.status_code == 401, response.status_code)
response = client.get("/api/muse/status", headers={"Authorization": "Bearer wrong-token"})
check("wrong bearer token -> 401", response.status_code == 401, response.status_code)

# Authorized status reuses the same live values as the iPhone status route.
response = client.get("/api/muse/status", headers=AUTH)
data = response.get_json()
check("authorized status -> 200", response.status_code == 200, response.status_code)
check("status includes room temperature", data["room_temp"] == 19.5, data)
check("status includes heating state", data["heating_active"] is True, data)
check("bridge response is no-store", response.headers.get("Cache-Control") == "no-store")

# The bridge token is not a login and does not unlock normal API routes.
response = client.get("/api/status", headers=AUTH)
check("bridge token cannot use normal status route", response.status_code == 401, response.status_code)

# Target changes use the existing temperature validation and rounding.
response = client.post("/api/muse/target", headers=AUTH, json={"target": 21.3})
check("authorized target -> 200", response.status_code == 200, response.status_code)
check("target rounds to nearest 0.5", response.get_json()["target"] == 21.5, response.get_json())
response = client.post("/api/muse/target", headers=AUTH, json={"target": 99})
check("invalid target -> 400", response.status_code == 400, response.status_code)

response = client.post("/api/muse/override/cancel", headers=AUTH, json={})
check("cancel override -> 200", response.status_code == 200, response.status_code)

# Schedule reads/writes use the existing schedule validation.
response = client.get("/api/muse/schedule", headers=AUTH)
check("authorized schedule -> 200", response.status_code == 200, response.status_code)
new_schedule = [{"time": "22:30", "temp": 17}, {"time": "06:30", "temp": 21}]
response = client.post("/api/muse/schedule", headers=AUTH, json={"schedule": new_schedule})
check("save schedule -> 200", response.status_code == 200, response.status_code)
check(
    "schedule is sorted",
    [entry["time"] for entry in response.get_json()["schedule"]] == ["06:30", "22:30"],
    response.get_json(),
)
duplicate = [{"time": "06:30", "temp": 21}, {"time": "06:30", "temp": 18}]
response = client.post("/api/muse/schedule", headers=AUTH, json={"schedule": duplicate})
check("duplicate schedule time -> 400", response.status_code == 400, response.status_code)

# Alert threshold uses the existing alert validation.
response = client.post("/api/muse/alerts", headers=AUTH, json={"alert_low": 15.5})
check("save alert temperature -> 200", response.status_code == 200, response.status_code)
check("alert temperature saved", response.get_json()["alert_low"] == 15.5, response.get_json())
response = client.post("/api/muse/alerts", headers=AUTH, json={"alert_low": 99})
check("invalid alert temperature -> 400", response.status_code == 400, response.status_code)

print("All tests passed")
