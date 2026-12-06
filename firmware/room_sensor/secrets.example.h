// Copy this file to secrets.h (in the same folder) and fill in your own values.
// secrets.h is NOT uploaded to GitHub, so your Wi-Fi password stays private.

#define WIFI_NAME     "your-wifi-name"
#define WIFI_PASSWORD "your-wifi-password"

// The home server's address on your Wi-Fi, with the port the app uses.
// Use the local address (like 192.168.1.50), NOT your public web address,
// so the sensor keeps working even when the internet is down.
#define SERVER_URL    "http://192.168.1.50:5000"

// On the server, run:  python room.py   - it shows the key. Paste it here.
#define SENSOR_KEY    "paste-the-key-here"
