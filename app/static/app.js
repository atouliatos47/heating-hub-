// Heating Hub - the code that runs on the iPhone.
// (The server only sends this page after you log in.)
// It does eight jobs:
//   1. Asks the server for fresh values every 5 seconds and shows them.
//   2. Lets you turn the ring, like the Salus, to change the target temperature.
//   3. Saves the new target on the server, so both iPhones show the same number.
//      A ring change lasts until the next schedule time ("override").
//   4. Switches between three screens: the big ring, settings, and the schedule.
//   5. Lets you edit and save the daily schedule.
//   6. Lets you flip between the light and dark screen.
//   7. Shows how to add the app to the home screen (iPhone, in Safari only).
//   8. Alerts: turn them on for this iPhone, send a test, set the alert temperature.

// ---------- Settings ----------
const REFRESH_SECONDS = 5;
const MIN_TEMP = 5;
const MAX_TEMP = 30;
const STEP = 0.5;                 // each "click" of the ring changes 0.5 °C
const DEGREES_PER_STEP = 18;      // how far you turn the ring for one click
const SHOW_TARGET_SECONDS = 3;    // after turning, show the target for 3 seconds
const MAX_SCHEDULE_TIMES = 8;     // the server checks this too

// ---------- What the screen knows ----------
let roomTemp = null;
let targetTemp = null;            // the server keeps the real value; this is our copy
let overrideUntil = null;         // "22:30" while a ring change is active, otherwise null
let editing = false;              // true while turning, and for 3 seconds after
let backToRoomTimer = null;
let saving = false;               // true while a new target is on its way to the server
let lastSavedAt = 0;              // when our last save finished (milliseconds)

// ---------- Small helpers ----------
function show(id, text) {
  document.getElementById(id).textContent = text;
}

function oneDecimal(number) {
  if (number === null || number === undefined) return "--";
  return Number(number).toFixed(1);
}

// 401 means "you are not logged in" (for example, the login ran out). Go to the login page.
function checkLoggedIn(response) {
  if (response.status === 401) {
    window.location.href = "/login";
    return false;
  }
  return true;
}

// Send JSON to the server and return its answer. Throws an error if it says no.
async function postJSON(url, body) {
  const response = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!checkLoggedIn(response)) throw new Error("Please log in");
  const data = await response.json();
  if (!response.ok) throw new Error(data.message || "Something went wrong");
  return data;
}

// ---------- Three screens ----------
// The address ends in #settings or #schedule when those screens are open.
// The buttons and the "Back" links just change the address.
// Using the address also means the iPhone "swipe back" gesture works in Safari.
function showScreen() {
  document.body.classList.toggle("show-settings", location.hash === "#settings");
  document.body.classList.toggle("show-schedule", location.hash === "#schedule");
  if (location.hash === "#schedule") loadSchedule();
}
window.addEventListener("hashchange", showScreen);

// ---------- Dark screen switch ----------
// theme.js (loaded at the top of the page) already chose the colours.
// Here we only make the switch show the right position and react when tapped.
const darkSwitch = document.getElementById("dark-switch");
darkSwitch.checked = getTheme() === "dark";
darkSwitch.addEventListener("change", () => {
  saveTheme(darkSwitch.checked ? "dark" : "light");
});

// ---------- "Add to home screen" tip ----------
// navigator.standalone is true when the app was opened from the iPhone home screen.
// So: show the tip on an iPhone or iPad in Safari, and hide it once the app is installed.
const isApple = /iPhone|iPad|iPod/.test(navigator.userAgent) ||
                (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1);   // iPads say "Mac"
if (isApple && !navigator.standalone) {
  document.getElementById("install-tip").classList.add("show");
}

// ---------- Draw the grip lines round the ring ----------
const dial = document.getElementById("dial");
const ticks = document.getElementById("ticks");
for (let i = 0; i < 60; i++) {
  const line = document.createElementNS("http://www.w3.org/2000/svg", "line");
  line.setAttribute("x1", 120);
  line.setAttribute("y1", 6);
  line.setAttribute("x2", 120);
  line.setAttribute("y2", 18);
  line.setAttribute("transform", `rotate(${i * 6} 120 120)`);   // one line every 6 degrees
  ticks.appendChild(line);
}

// ---------- Show the numbers ----------
function drawDial() {
  if (editing) {
    show("dial-label", "Set to");
    show("big-number", oneDecimal(targetTemp));
    show("dial-small", `Room ${oneDecimal(roomTemp)}°C`);
  } else {
    show("dial-label", "Living room");
    show("big-number", oneDecimal(roomTemp));
    const until = overrideUntil ? ` · until ${overrideUntil}` : "";
    show("dial-small", `Target ${oneDecimal(targetTemp)}°C${until}`);
  }
  document.body.classList.toggle("editing", editing);

  // Under the ring: the hint, or "Until 22:30 · Back to schedule"
  document.body.classList.toggle("override", overrideUntil !== null && !editing);
  show("override-text", `Until ${overrideUntil}`);

  // The settings screen shows the same numbers
  show("settings-room", oneDecimal(roomTemp));
  show("settings-target", oneDecimal(targetTemp));
  show("target-note", overrideUntil ? `until ${overrideUntil}` : "from schedule");
}

// ---------- Turning the ring ----------
let dragging = false;
let lastAngle = null;         // where the finger was last time, in degrees
let turned = 0;               // degrees turned since the last click
let ringAngle = 0;            // how far the grip lines have turned (for the picture)
let targetBeforeTurn = null;  // so we only save if the number really changed

// The angle of the finger, measured round the centre of the dial.
function angleAt(event) {
  const box = dial.getBoundingClientRect();
  const x = event.clientX - (box.left + box.width / 2);
  const y = event.clientY - (box.top + box.height / 2);
  if (Math.hypot(x, y) < 30) return null;     // too near the centre, the angle jumps about
  return Math.atan2(y, x) * 180 / Math.PI;
}

function changeTarget(amount) {
  const newTemp = Math.min(MAX_TEMP, Math.max(MIN_TEMP, targetTemp + amount));
  if (newTemp === targetTemp) return;          // at the end stop, the ring stops turning
  targetTemp = newTemp;
  ringAngle += amount > 0 ? DEGREES_PER_STEP : -DEGREES_PER_STEP;
  ticks.setAttribute("transform", `rotate(${ringAngle} 120 120)`);
  drawDial();
}

function turnBy(degrees) {
  turned += degrees;
  while (turned >= DEGREES_PER_STEP) {          // clockwise: warmer
    changeTarget(+STEP);
    turned -= DEGREES_PER_STEP;
  }
  while (turned <= -DEGREES_PER_STEP) {         // anticlockwise: cooler
    changeTarget(-STEP);
    turned += DEGREES_PER_STEP;
  }
}

dial.addEventListener("pointerdown", (event) => {
  if (targetTemp === null) return;              // nothing loaded yet
  dragging = true;
  lastAngle = angleAt(event);
  turned = 0;
  targetBeforeTurn = targetTemp;
  dial.setPointerCapture(event.pointerId);      // keep following the finger, even off the dial
  editing = true;
  clearTimeout(backToRoomTimer);
  drawDial();
});

dial.addEventListener("pointermove", (event) => {
  if (!dragging) return;
  const angle = angleAt(event);
  if (angle === null) return;
  if (lastAngle === null) {
    lastAngle = angle;
    return;
  }
  let change = angle - lastAngle;
  // Crossing the "9 o'clock" line jumps from +180 to -180. Fix that jump.
  if (change > 180) change -= 360;
  if (change < -180) change += 360;
  lastAngle = angle;
  turnBy(change);
});

function stopTurning() {
  if (!dragging) return;
  dragging = false;
  lastAngle = null;
  if (targetTemp !== targetBeforeTurn) saveTarget(targetTemp);
  backToRoomTimer = setTimeout(() => {
    editing = false;
    drawDial();
  }, SHOW_TARGET_SECONDS * 1000);
}
dial.addEventListener("pointerup", stopTurning);
dial.addEventListener("pointercancel", stopTurning);

// ---------- Saving the target on the server ----------
let saveErrorTimer = null;

function showSaveError(message) {
  show("banner", message);
  document.body.classList.add("save-failed");
  clearTimeout(saveErrorTimer);
  saveErrorTimer = setTimeout(() => document.body.classList.remove("save-failed"), 4000);
}

async function saveTarget(value) {
  saving = true;
  try {
    const data = await postJSON("/api/target", { target: value });
    targetTemp = data.target;       // the server's answer is the real value
    overrideUntil = data.until;     // e.g. "22:30", or null if it matches the schedule
  } catch (error) {
    showSaveError("Couldn't save the new temperature");   // the next refresh puts back the server's value
  } finally {
    saving = false;
    lastSavedAt = Date.now();
    drawDial();
  }
}

// "Back to schedule": cancel the ring change
document.getElementById("resume-button").addEventListener("click", async () => {
  saving = true;
  try {
    const data = await postJSON("/api/override/cancel", {});
    targetTemp = data.target;
    overrideUntil = null;
  } catch (error) {
    showSaveError("Couldn't go back to the schedule");
  } finally {
    saving = false;
    lastSavedAt = Date.now();
    drawDial();
  }
});

// Take the target from the server, so a change on the other phone shows here too.
// But NOT when:
//   - you are turning the ring right now, or just turned it (editing)
//   - a save is on its way (saving)
//   - this answer was asked for before our last save finished, so it may be old
function syncTarget(data, askedAt) {
  if (data.target_temp === undefined || data.target_temp === null) return;
  if (editing || saving || askedAt < lastSavedAt) return;
  targetTemp = data.target_temp;
  overrideUntil = data.override_until ?? null;
}

// ---------- The schedule screen ----------
let scheduleRows = [];            // our copy while editing, e.g. [{time: "06:30", temp: 21}]
const rowsBox = document.getElementById("schedule-rows");

function scheduleMessage(text, isError = false) {
  const message = document.getElementById("schedule-message");
  message.textContent = text;
  message.classList.toggle("error", isError);
}

async function loadSchedule() {
  scheduleMessage("");
  try {
    const response = await fetch("/api/schedule");
    if (!checkLoggedIn(response)) return;
    scheduleRows = (await response.json()).schedule;
    drawSchedule();
  } catch (error) {
    scheduleMessage("Couldn't load the schedule", true);
  }
}

// Make a small HTML element: make("button", "step", "−")
function make(tag, className, text) {
  const element = document.createElement(tag);
  if (className) element.className = className;
  if (text !== undefined) element.textContent = text;
  return element;
}

function drawSchedule() {
  rowsBox.replaceChildren();               // clear the old rows
  scheduleRows.forEach((row, index) => {
    const line = make("div", "schedule-row");

    // The time: the iPhone shows its own time wheel when you tap it
    const time = make("input", "time-input");
    time.type = "time";
    time.value = row.time;
    time.addEventListener("change", () => {
      row.time = time.value;
      scheduleMessage("Not saved yet");
    });

    // The temperature: − and + buttons, 0.5 °C each
    const stepper = make("div", "stepper");
    const minus = make("button", "step", "−");
    const value = make("span", "step-value", `${oneDecimal(row.temp)}°`);
    const plus = make("button", "step", "+");
    for (const [button, amount] of [[minus, -STEP], [plus, STEP]]) {
      button.type = "button";
      button.addEventListener("click", () => {
        row.temp = Math.min(MAX_TEMP, Math.max(MIN_TEMP, row.temp + amount));
        value.textContent = `${oneDecimal(row.temp)}°`;
        scheduleMessage("Not saved yet");
      });
    }
    stepper.append(minus, value, plus);

    // Remove this row (but always keep at least one)
    const remove = make("button", "remove", "×");
    remove.type = "button";
    remove.setAttribute("aria-label", "Remove this time");
    remove.disabled = scheduleRows.length === 1;
    remove.addEventListener("click", () => {
      scheduleRows.splice(index, 1);
      drawSchedule();
      scheduleMessage("Not saved yet");
    });

    line.append(time, stepper, remove);
    rowsBox.append(line);
  });
  document.getElementById("add-time").disabled = scheduleRows.length >= MAX_SCHEDULE_TIMES;
}

document.getElementById("add-time").addEventListener("click", () => {
  // Pick an hour that isn't used yet, starting at 12:00
  const used = new Set(scheduleRows.map((row) => row.time));
  let hour = 12;
  while (used.has(`${String(hour).padStart(2, "0")}:00`)) hour = (hour + 1) % 24;
  scheduleRows.push({ time: `${String(hour).padStart(2, "0")}:00`, temp: 20 });
  drawSchedule();
  scheduleMessage("Not saved yet");
});

document.getElementById("save-schedule").addEventListener("click", async () => {
  try {
    const data = await postJSON("/api/schedule", { schedule: scheduleRows });
    scheduleRows = data.schedule;        // the server sends it back sorted by time
    drawSchedule();
    scheduleMessage("Saved ✓");
    lastSavedAt = 0;                     // let the next refresh pick up the new target straight away
    refresh();
  } catch (error) {
    scheduleMessage(error.message, true);   // e.g. "Two rows have the same time"
  }
});

// ---------- Alerts on this iPhone ----------
// Alerts need a service worker and the Push feature. On an iPhone, the Push feature
// only exists when the app is opened from the home screen, not in a Safari tab.
const pushSupported = "serviceWorker" in navigator && "PushManager" in window && window.isSecureContext;
const BLOCKED_TEXT = "Notifications are blocked. Turn them on in iPhone Settings → Notifications → Heating.";
let swRegistration = null;
let pushKey = null;
let alertLow = null;
let alertChangedAt = 0;           // so a refresh doesn't undo a tap that is still saving

// state is "unsupported", "off", "on" or "blocked" - the CSS shows the right buttons
function alertsView(state, text) {
  document.body.dataset.alerts = state;
  show("alerts-status", text);
}

async function setupAlerts() {
  if (!pushSupported) {
    alertsView("unsupported", isApple
      ? "Alerts work in the installed app. Add it to your home screen first (see the tip below)."
      : "This browser can't show alerts.");
    return;
  }
  try {
    swRegistration = await navigator.serviceWorker.register("/sw.js");
    const response = await fetch("/api/push/key");
    if (!checkLoggedIn(response)) return;
    pushKey = (await response.json()).key;     // fetched now, so the tap later has nothing slow to wait for
    const existing = await swRegistration.pushManager.getSubscription();
    if (Notification.permission === "denied") alertsView("blocked", BLOCKED_TEXT);
    else if (existing) alertsView("on", "Alerts are on for this iPhone ✓");
    else alertsView("off", "Alerts are off on this iPhone.");
  } catch (error) {
    alertsView("unsupported", "Couldn't set up alerts here.");
  }
}

// The key arrives as text; the iPhone wants it as raw bytes.
function keyToBytes(base64url) {
  const padding = "=".repeat((4 - (base64url.length % 4)) % 4);
  const base64 = (base64url + padding).replace(/-/g, "+").replace(/_/g, "/");
  return Uint8Array.from(atob(base64), (char) => char.charCodeAt(0));
}

document.getElementById("alerts-on").addEventListener("click", async () => {
  // iPhones only show "Allow notifications?" straight after a tap,
  // so we subscribe right here in the tap, with nothing slow before it.
  try {
    const subscription = await swRegistration.pushManager.subscribe({
      userVisibleOnly: true,                    // every alert will be shown - Apple requires this
      applicationServerKey: keyToBytes(pushKey),
    });
    await postJSON("/api/push/subscribe", { subscription: subscription.toJSON() });
    alertsView("on", "Alerts are on for this iPhone ✓");
  } catch (error) {
    if (Notification.permission === "denied") alertsView("blocked", BLOCKED_TEXT);
    else alertsView("off", "Couldn't turn on alerts. Please try again.");
  }
});

document.getElementById("alerts-test").addEventListener("click", async () => {
  show("alerts-status", "Sending...");
  try {
    await postJSON("/api/push/test", {});
    show("alerts-status", "Test sent ✓ It should arrive in a few seconds.");
  } catch (error) {
    show("alerts-status", error.message);
  }
});

document.getElementById("alerts-off").addEventListener("click", async () => {
  try {
    const subscription = await swRegistration.pushManager.getSubscription();
    if (subscription) {
      await postJSON("/api/push/unsubscribe", { endpoint: subscription.endpoint });
      await subscription.unsubscribe();
    }
  } catch (error) {
    // Even if the server didn't hear, the iPhone has stopped; the server forgets it at the next alert.
  }
  alertsView("off", "Alerts are off on this iPhone.");
});

// The alert temperature (shared by both phones): − and + save straight away
function changeAlertLow(amount) {
  if (alertLow === null) return;
  alertLow = Math.min(25, Math.max(5, alertLow + amount));
  alertChangedAt = Date.now();
  show("alert-low", `${oneDecimal(alertLow)}°`);
  postJSON("/api/alerts", { alert_low: alertLow })
    .catch(() => showSaveError("Couldn't save the alert temperature"));
}
document.getElementById("alert-minus").addEventListener("click", () => changeAlertLow(-STEP));
document.getElementById("alert-plus").addEventListener("click", () => changeAlertLow(STEP));

function syncAlertLow(serverValue) {
  if (serverValue === undefined || Date.now() - alertChangedAt < 3000) return;
  alertLow = serverValue;
  show("alert-low", `${oneDecimal(alertLow)}°`);
}

// ---------- Getting fresh values from the server ----------

// Where the room temperature came from, e.g. "sensor · 20 s ago"
function roomNote(source, ageSeconds) {
  if (source === "sensor") {
    const age = ageSeconds < 90 ? `${ageSeconds} s ago` : `${Math.round(ageSeconds / 60)} min ago`;
    return `sensor · ${age}`;
  }
  return "no reading from the sensor";
}

function setStatus(text) {
  show("status-text", text);       // inside the ring
  show("settings-status", text);   // on the settings screen
}

// Two kinds of "offline":
//   - the boiler switch (the Shelly) can't be reached: the room temperature still comes
//     from the sensor, so it is still true - we keep showing it
//   - Heating Hub itself can't be reached: every number is old, so we fade them ("stale")
// "Updated" keeps the time of the last good answer, so you can see how old the numbers are.
function goOffline(message, stale) {
  document.body.classList.remove("thermo-down", "sensor-down");   // "can't reach" is the bigger problem
  document.body.classList.add("offline");
  document.body.classList.toggle("stale", stale);
  document.body.classList.remove("heating");
  show("banner", message);
  setStatus("Offline");
}

async function refresh() {
  const askedAt = Date.now();
  try {
    const response = await fetch("/api/status");
    if (!checkLoggedIn(response)) return;
    const data = await response.json();

    syncTarget(data, askedAt);
    syncAlertLow(data.alert_low);
    show("thermostat-reason", data.thermostat_reason ?? "--");

    // The room temperature comes from the sensor, so we have it even if the Shelly is offline
    roomTemp = data.room_temp;
    show("room-note", roomNote(data.room_source, data.room_age));
    show("updated", data.time);

    if (!data.online) {
      goOffline("Can't reach the boiler switch", false);
      drawDial();
      return;
    }
    document.body.classList.remove("offline", "stale");

    // Problems, the biggest first. Only one message fits in the banner.
    //   - the thermostat (the brain) has stopped: nobody is controlling the heating
    //   - no fresh reading from the room sensor: the thermostat has paused the heating
    const thermoDown = !data.thermostat_running;
    const sensorDown = data.room_temp === null;
    document.body.classList.toggle("thermo-down", thermoDown);
    document.body.classList.toggle("sensor-down", sensorDown);
    if (!document.body.classList.contains("save-failed")) {
      if (thermoDown) show("banner", "Thermostat is not running");
      else if (sensorDown) show("banner", "No reading from the room sensor");
    }

    document.body.classList.toggle("heating", data.heating_active);
    if (sensorDown) setStatus("No sensor");
    else setStatus(data.heating_active ? "Heating" : "Idle");
    drawDial();
  } catch (error) {
    // The Heating Hub server itself did not answer.
    goOffline("Can't reach Heating Hub", true);
  }
}

showScreen();
refresh();
setupAlerts();
setInterval(refresh, REFRESH_SECONDS * 1000);

// When you come back to the app on the iPhone, refresh straight away.
document.addEventListener("visibilitychange", () => {
  if (!document.hidden) refresh();
});
