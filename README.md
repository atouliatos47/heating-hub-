# Heating Hub

My own simple thermostat web app for my Worcester Greenstar boiler.
My family and I use it on our iPhones.
An AtStudios project.

You are welcome to build your own! See **Build your own** below for the parts list,
and the 3D-printed cases for the room sensor.

## The goal

- Turn the heating up or down from our iPhones, at home or from work
- A daily schedule, so nobody at home has to touch it
- See the living room temperature
- Get an alert if the house gets too cold
- Both of us can use it, each with our own login
- Cheap: about £20 of parts, no fancy extras
- Learn how a thermostat really works by building one myself

## How it fits together

```
   My iPhone       Family iPhone   
        \               /
         \  web app    /
          v           v
Heating Hub (Flask, on my home server)  <---- Wi-Fi ----  Room sensor
    |                                                    (D1 mini + DS18B20,
    |  Wi-Fi                                              in the living room)
    v
Shelly 1 Gen3 relay (small box next to the boiler's fused spur)
    |
    |  2 wires to the boiler's thermostat terminals
    v
Worcester Greenstar boiler
```

- The **Shelly relay** is a switch I can work over Wi-Fi.
  Closed = "please heat", open = "stop". It does the same job as the Salus receiver.
  The boiler does everything else itself (flame, pump, hot water, safety).
- The **room sensor** tells Heating Hub the living room temperature every 30 seconds.
- **Heating Hub** is my app. It compares the room with the target and switches the relay.
- Until the hardware is fitted, a **fake house** program pretends to be both the
  Shelly and the sensor, so I can build and test everything with no hardware.
- The app runs on my **home server**, because it must reach the Shelly and the sensor
  on my home Wi-Fi.
- From outside the house we open it at our own web address (for example **heating.example.com**), through Cloudflare.

## Built for iPhone

- Phone-first design: big text, big buttons, easy to use with one thumb.
- Installs on the home screen from Safari (Share → Add to Home Screen),
  so it opens like a normal app, full screen, with its own icon.
- Colours matched to our living room:
  - **Light (Walls)**, the default: cream background like the walls, chocolate brown numbers like the sofa.
  - **Dark (Sofa)**: chocolate background, cream numbers. Calmer in the evening.
  - Both: the ring is green like the chair when idle, and brass like the stove knob when heating.

## Build steps

We build one step at a time.

1. [x] Create the repo
2. [x] Write the plan (this file)
3. [x] Fake house: pretends to be the Shelly relay and the room sensor
4. [x] Heating Hub app: phone-first page with a Salus-style ring to turn
5. [x] Save the target temperature on the server, so both iPhones see the same value
6. [x] Login for two users
7. [x] Make it installable on iPhone (home screen icon, full screen)
8. [x] Thermostat: the heating follows the target (its own program, the "brain")
9. [x] Daily schedule: turning the ring lasts until the next schedule time
10. [x] Room sensor code for the D1 mini (DHT11 to test, DS18B20 for real)
11. [x] Alerts on our iPhones: living room too cold, room sensor stopped
12. [x] Keep it simple: a Shelly relay (about £20) instead of the EMS gateway (about £120)
13. [ ] Hardware: fit the Shelly at the boiler, fit the DS18B20 to the D1 mini
14. [ ] Switch from the fake house to the real Shelly and sensor
15. [ ] Run it on my home server at my own web address, with Cloudflare Access as an extra lock

## Run the app

You need three windows (terminals). Start them in this order.

**Window 1 - the Heating Hub app (the remote control):**

```
cd app
pip install -r requirements.txt
python add_user.py      (first time only - run it once for each person)
python app.py
```

**Window 2 - the fake house (until the real Shelly and sensor are fitted):**

```
cd fake_house
pip install -r requirements.txt
python fake_house.py
```

**Window 3 - the thermostat (the brain):**

```
cd app
python thermostat.py
```

Open http://localhost:5000 on the computer and log in.

To try it on your iPhone, connect it to the same Wi-Fi and open
`http://<computer's IP address>:5000` in Safari. (On Windows, type `ipconfig`
to find the IP address. It looks like 192.168.1.20.)

## How the screens work

There are three screens.

*Main screen - the big ring:*

- The ring fills the screen. The middle shows the living room temperature,
  the target, and **Heating** or **Idle**.
- Turn the ring clockwise for warmer and anticlockwise for cooler, like the Salus.
  Each click is 0.5 °C. While you turn, the middle shows the target in brass,
  then goes back to the room temperature after 3 seconds.
- The ring turns brass while the heating is on.
- When you turn the ring, the change lasts **until the next schedule time**.
  The middle shows "Target 22.5°C · until 22:30", and under the ring you see
  **Until 22:30 · Back to schedule**. Tap "Back to schedule" to cancel the change early.
- Tap **Schedule** or **Settings** at the bottom.

*Schedule screen:*

- One schedule for every day. Each row is a time and a temperature:
  from that time, the heating aims for that temperature.
- Tap a time to change it (the iPhone shows its time wheel).
  Use **−** and **+** to change the temperature in 0.5 °C steps. **×** removes a row.
- **+ Add a time** adds a row (up to 8). Then tap **Save**.
- Saving a new schedule also cancels any ring change, so the new plan starts at once.
- The server checks everything: no two rows with the same time, temperatures 5-30 °C.

*Settings screen:*

- What the thermostat is doing, in plain words, for example "Heating until 20.2°C".
- The room temperature (and how old the sensor's last reading is) and the target.
- **Alerts** (see below).
- **Dark screen** switch. Each iPhone remembers its own choice,
  so each person can choose differently.
- Log out at the bottom. Tap **‹ Back** to go back to the ring.

*If something is wrong, a banner shows at the top:*

| Banner | What it means |
|---|---|
| Can't reach the boiler switch | The Shelly is not answering (power or Wi-Fi). |
| Thermostat is not running | Nobody is controlling the heating. Restart `thermostat.py`. |
| No reading from the room sensor | The thermostat has paused the heating. The Salus backup takes over. |
| Can't reach Heating Hub | The server is not answering. The old numbers fade. |

*Logging in:*

- Each person has their own username and password. Make them on the server
  with `python add_user.py`. Run it again with the same username to change a password.
- Passwords are saved as hashes (scrambled one way) in `app/users.json`.
  That file, and `app/secret_key.txt`, stay on the server and are not in GitHub.
- Once logged in, the iPhone stays logged in for 90 days.
- After 5 wrong passwords, that username is locked for 5 minutes.

*Where things are saved:*

- The target, the schedule and the alert temperature are in `app/settings.json`,
  so they survive a restart. This file is not in GitHub, because it belongs to the server.
- The server works out the target fresh every time, from the schedule or a ring change,
  so it is always right for the time of day.

## How the thermostat works

`app/thermostat.py` runs as its own program. The web app is only the remote control:
if the web app stops or is updated, the thermostat carries on.

Every 30 seconds it reads the room temperature and the target, decides,
and switches the Shelly on or off.

- **The gap (hysteresis):** with a target of 20 °C, it starts heating below 19.7 °C
  and stops at 20.2 °C. Without this gap the relay would click on and off all the time.
- **Boiler protection:** once it switches on or off, it stays that way for at least 5 minutes.
  Switching too often (short cycling) wears out a boiler.
- **It repeats the command every 30 seconds**, so if the Shelly restarts, it gets the right
  setting again straight away.
- **Safety timer:** every "ON" also tells the Shelly "switch yourself OFF in 10 minutes".
  The next "ON" (30 seconds later) starts the 10 minutes again, so normally it never runs out.
  But if the server, the thermostat or the Wi-Fi dies, the Shelly switches the heating off
  by itself within 10 minutes. The heating can never be left on with nobody watching.
- **No room temperature:** it stops heating and says so.
- **Clean stop** (Ctrl+C, or the server stopping the service): it switches the heating off.
  The Salus backup keeps the house warm.
- **If the thermostat stops**, a banner on both iPhones says "Thermostat is not running".

Test the decisions and the schedule sums without any hardware:

```
cd app
python test_thermostat.py
python test_schedule.py
```

## The Shelly relay

**Part:** Shelly 1 Gen3 (about £20). It has two separate sides:

- **Power side** (L and N): it needs mains power to run its Wi-Fi.
- **Switch side** (I and O): a "dry contact", a plain switch with nothing else connected.
  This goes to the boiler's thermostat terminals, in place of the link wire.

**Where it goes:** in a small surface box next to the boiler's fused spur, powered from the
spur's output side. The boiler's own mains wiring is not changed.

**Before any wiring:**

- **Power off at the fused spur**, and check it is dead.
- Take a photo of the boiler's terminal strip (behind the bottom panel) first, so we can
  confirm the terminal names and how the Salus receiver is connected. (Open question below.)
- The wire from the Shelly to the boiler carries 230 V, so use proper mains flex.
- If in any doubt, ask an electrician. Never open the boiler's gas parts.

**Set up in the Shelly app (once):**

1. Connect the Shelly to the home Wi-Fi.
2. Give it a fixed address in the router (for example 192.168.1.60),
   so Heating Hub can always find it.
3. **Power on default: OFF.** After a power cut, it starts with the heating off,
   and the thermostat switches it on again if needed.
4. **Input mode: Detached.** Nothing is wired to its SW terminal.
5. Set a password (the username is always `admin`).

**Point Heating Hub at it** (step 14) with two settings (environment variables)
for both `app.py` and `thermostat.py`:

```
SHELLY_URL=http://192.168.1.60
SHELLY_PASSWORD=the password you set
```

**Check the safety timer on the real Shelly:** while it is heating, open
`http://192.168.1.60/rpc/Switch.GetStatus?id=0` in a browser, then again 30 seconds later.
The number `timer_started_at` should change each time. That proves each "ON" restarts
the 10 minutes. (The fake house works this way; the Shelly papers don't say it clearly.)

## The room sensor

A Wemos D1 mini (ESP8266) in the living room reads the temperature every 30 seconds
and sends it to Heating Hub over the home Wi-Fi. The code is in `firmware/room_sensor/`.

**Parts**

- Wemos D1 mini (ESP8266)
- For testing: the DHT11 (blue). It only reads whole degrees and can be 2 °C out,
  so it is not good enough for the real thermostat.
- For real use: a DS18B20 on a cable with an adapter board (about ±0.5 °C).

**Wiring** - keep the sensor at least 15-20 cm from the board on its wire,
because the board gets warm when the Wi-Fi is on and would make the reading too high.

| Sensor pin | D1 mini |
|---|---|
| S / DAT (data) | D5 |
| + / VCC | 3V3 |
| - / GND | G |

**Arduino IDE setup (once)**

1. File → Preferences → Additional boards manager URLs, add:
   `http://arduino.esp8266.com/stable/package_esp8266com_index.json`
2. Tools → Board → Boards Manager: install **esp8266**.
3. Choose the board **LOLIN(WEMOS) D1 R2 & mini**.
4. Library Manager: install **DHT sensor library** (Adafruit) and **Adafruit Unified Sensor**.
   For the DS18B20 also install **OneWire** and **DallasTemperature**.

**Upload**

1. On the server, run `python room.py` to see the sensor key.
   (`app.py` makes it the first time it runs, in `app/sensor_key.txt`.)
2. In `firmware/room_sensor/`, copy `secrets.example.h` to `secrets.h` and fill in your
   Wi-Fi name and password, the server's local address (like `http://192.168.1.50:5000`),
   and the sensor key. `secrets.h` is not uploaded to GitHub.
3. Open `room_sensor.ino` and upload it. Open the Serial Monitor at 115200 to watch it.
   The blue light on the board blinks each time a reading is sent.
4. On the Settings screen, the Room tile shows **sensor · 20 s ago**.

**When the DS18B20 arrives:** change `#define USE_DS18B20 0` to `1` at the top of
`room_sensor.ino`, wire it the same way, and upload again.

**If it reads a bit high or low** compared with a good thermometer, set `TEMP_OFFSET`
in `room_sensor.ino` (for example `-0.4` if it reads 0.4 too high).

**Safety**

- The sensor uses its own key, not a login. Without the right key, the server refuses the reading.
- The server refuses impossible readings (below -10 °C or above 50 °C), like the -127
  a DS18B20 sends when it is unplugged.
- A reading older than 10 minutes is not trusted. With no fresh reading, the thermostat
  pauses the heating and the Salus backup takes over.
- The sensor sends to the server's local address, not over the internet,
  so it keeps working if the internet is down.

## Alerts on our iPhones

Both iPhones get a notification when:

- **The living room is cold:** below the alert temperature (16 °C to start).
- **The room sensor stopped:** then Heating Hub can't see the temperature at all,
  so it pauses the heating and the Salus backup takes over.

Each alert is sent **once** when it starts, **again every hour** while it lasts,
and an **"all good"** message is sent when it is over. "Warm again" only comes
0.5 °C above the alert temperature, so a room hovering at 16 °C doesn't send
message after message.

The thermostat checks every 30 seconds and sends the alerts, so they arrive
even when the app is closed.

**Turn them on (on each iPhone):**

1. Install the app on the home screen first (see below). iPhones only allow
   alerts from an installed app, not from a Safari tab.
2. Open the app → **Settings** → **Alerts** → **Turn on alerts on this iPhone**.
3. Tap **Allow** when the iPhone asks.
4. Tap **Send a test alert** to check it works.

Use **−** and **+** to change the alert temperature. It is shared by both iPhones.

Good to know:

- iPhone alerts need the app on **https**, so they start working once it runs on
  your own web address (step 15). On a computer you can try them at http://localhost:5000.
- The server's keys (`app/vapid_private.pem`) and the list of iPhones
  (`app/push_subscriptions.json`) stay on the server and are not in GitHub.
- Set `VAPID_EMAIL` to your own email (for example `mailto:me@mydomain.com`).
  Apple uses it to contact whoever runs the server.
- If an iPhone turns alerts off or the app is removed, the server forgets it by itself.
- If sending fails (for example, no internet), the thermostat carries on. An alert that
  fails must never stop the heating.

Test the alert decisions without any iPhone:

```
cd app
python test_alerts.py
```

## Install on an iPhone

1. Open the app in **Safari** and log in.
2. Tap the **Share** button (the square with an arrow).
3. Tap **Add to Home Screen**, then **Add**.

The **Heating** icon appears on the home screen. It opens full screen, like a normal app,
with no Safari bars.

Good to know:

- The installed app has its own storage, separate from Safari.
  So you log in once more inside the app, and choose light or dark again.
- The Settings screen shows an "Add to your home screen" tip in Safari.
  It disappears once you use the installed app.
- The icon is `app/static/icon.svg`. The PNG sizes in `app/static/icons/` are made from it.
- The time and battery bar at the top is white with dark text (Apple's "default" style),
  because white text would not show on the cream background.

## Try the fake house

With the fake house running (window 2 above), open these in a browser:

- http://localhost:5001/ - what the fake house is doing: relay, safety timer, room temperature
- http://localhost:5001/rpc/Switch.GetStatus?id=0 - the same answer the real Shelly gives
- http://localhost:5001/fake/sensor?on=false - pretend the sensor broke
- http://localhost:5001/fake/sensor?on=true - mend it again

The pretend room warms up and cools down 10 times faster than real life
(set `FAKE_SPEED` to change that). The safety timer runs in real seconds, like the real Shelly.

**Test the safety timer:** with the heating on, stop the thermostat hard
(close its window). Within 10 minutes the fake house says "Safety timer ran out -
relay switched itself OFF". To see it faster, start the thermostat with
`AUTO_OFF_SECONDS=20`.

## Muse bridge

Muse Heating Hub v1.0 can use this home-server app as its source of truth, so the
ESP room sensor, schedule, thermostat brain and Shelly safety behaviour stay at home.
Muse is only another remote control; it does not replace `thermostat.py`.

The bridge routes are:

- `GET /api/muse/status`
- `POST /api/muse/target` with `{"target": 21.5}`
- `POST /api/muse/override/cancel`
- `GET /api/muse/schedule`
- `POST /api/muse/schedule` with `{"schedule": [{"time": "06:30", "temp": 21}]}`
- `POST /api/muse/alerts` with `{"alert_low": 16}`

Every bridge request must send `Authorization: Bearer <token>`. The token is read
only from the `MUSE_BRIDGE_TOKEN` environment variable on the home server. If it is
missing or shorter than 32 characters, every bridge route returns `503` and stays off.
The token does not log Muse in and cannot be used on the normal iPhone routes.

**Set it up safely:**

1. Generate a long random token on the home server, for example with
   `python -c "import secrets; print(secrets.token_urlsafe(48))"`.
2. Put that value in the home server's environment as `MUSE_BRIDGE_TOKEN` for
   `app.py` only. Do not put it in GitHub, the README, a screenshot or chat.
3. Save the same token in Muse's Secure Vault when Muse asks for the Heating Hub
   bridge credential.
4. In Cloudflare Access, keep the existing protection on the whole Heating Hub
   hostname, then add a narrowly scoped Bypass policy/application only for
   `heating.example.com/api/muse/*` (use your real hostname). Do not bypass `/`,
   `/login`, `/api/status`, `/api/target`, `/api/schedule` or any other route.
   The bridge bearer token is the lock for that one path.
5. Restart `app.py`, then let Muse make a read-only status check before trying a
   target or schedule change.

To turn the bridge off, remove `MUSE_BRIDGE_TOKEN` and restart `app.py`, or remove
the Cloudflare `/api/muse/*` bypass. To rotate the token, set a new value on the
server, restart `app.py`, and update the copy in Muse's Secure Vault.

Test the bridge without hardware:

```
cd app
python test_muse_bridge.py
```

## Safety rules

- The boiler keeps all its own safety controls. The Shelly only does what the Salus does:
  ask for heat, or stop asking.
- If the Wi-Fi, the server or the thermostat goes down, the Shelly switches the heating off
  by itself within 10 minutes (the safety timer).
- After a power cut the Shelly starts OFF (its "power on default").
- The Salus thermostat stays fitted as a backup, set to a minimum temperature.
- Only people who log in can see or change the heating from the iPhone app. The
  optional Muse bridge has its own long bearer token and is off unless configured.
- Because it is on the internet, it has two locks: Cloudflare Access first
  (a code sent to our email), then the app's own login. The only Cloudflare
  exception is `/api/muse/*`, which still requires the bridge token.
- Power off at the fused spur before any wiring at the boiler.

## Decisions

- **Shelly relay, not the EMS gateway:** we only need on/off and a schedule.
  The Shelly costs about £20 instead of about £120, and it is much simpler.
  The price: no boiler details (flow temperature, pressure, fault codes) in the app.
- **Room sensor:** a Wemos D1 mini (ESP8266) with a DS18B20 in the living room, sending the
  temperature over the home Wi-Fi.
- **Turning the ring:** the change lasts until the next schedule time, then the schedule
  takes over again.
- **Fail-safe:** the Salus stays fitted, set to a minimum (for example 16 °C), so the house
  never gets too cold if the app fails.
- **The thermostat runs on the server** as its own program, separate from the web app.

## Build your own

What I used (about £20 plus a Shelly relay):

- **Wemos D1 mini** (ESP8266) for the room sensor
- **DS18B20** waterproof temperature probe, with its small adapter board
  (the board has the 4.7k pull-up resistor the probe needs)
- A micro-USB cable and a 5 V USB plug to power the sensor
- **Shelly 1 Gen3** relay next to the boiler
- A small always-on computer for the app (I use a mini PC as a home server)

**Safety:** the Shelly connects to mains power and to the boiler. Have it fitted by a
qualified electrician or heating engineer. The room sensor is low voltage (USB) only.

**3D-printed cases for the room sensor:** a wall case, plus four living-room ornaments
that hide the sensor (ribbed vase, plant pot, balanced stones and slatted arch).
The probe sits at the bottom and the D1 mini at the top, so the board's heat
doesn't change the reading. Search **andreas43** on MakerWorld for the files.

**Videos:** YouTube **@andreas43**.

## Open questions

- How exactly is the Salus receiver connected to the boiler's thermostat terminals,
  and do we wire the Shelly beside it so either one can ask for heat? (Photo of the
  terminal strip first - step 13.)
- Does each "ON" restart the real Shelly's safety timer? (Check in step 14, see above.)

## Ideas for later

- A log of who changed the temperature and when.
