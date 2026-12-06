// Heating Hub - service worker.
//
// A service worker is a small script the iPhone keeps running for the app,
// even when the app is closed. Ours has one job: when the server sends an alert,
// show it as a notification. Tapping the notification opens the app.

self.addEventListener("install", () => self.skipWaiting());          // use a new version straight away
self.addEventListener("activate", (event) => event.waitUntil(self.clients.claim()));

self.addEventListener("push", (event) => {
  let data = {};
  try {
    data = event.data ? event.data.json() : {};
  } catch (error) {
    data = { body: event.data ? event.data.text() : "" };
  }

  // Apple only allows pushes that show a notification the person can see,
  // so we always show one.
  event.waitUntil(
    self.registration.showNotification(data.title || "Heating Hub", {
      body: data.body || "",
      icon: "/static/icons/icon-192.png",
      tag: data.tag,              // a new "cold" alert replaces the old "cold" alert
    })
  );
});

// Tapping the notification: bring the app to the front, or open it.
self.addEventListener("notificationclick", (event) => {
  event.notification.close();
  event.waitUntil(
    self.clients.matchAll({ type: "window" }).then((windows) => {
      for (const window of windows) {
        if ("focus" in window) return window.focus();
      }
      return self.clients.openWindow("/");
    })
  );
});
