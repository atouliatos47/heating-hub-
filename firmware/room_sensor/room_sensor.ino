/*
  Heating Hub - living room sensor
  Board: LOLIN (WEMOS) D1 mini (ESP8266)

  Every 30 seconds it reads the temperature and sends it to Heating Hub
  over the home Wi-Fi. The small blue light on the board blinks once
  each time the server says "OK".

  Wiring - keep the sensor on a wire, at least 15-20 cm from the board,
  because the board gets warm when the Wi-Fi is on:

    DHT11 (blue, for testing)     DS18B20 adapter board
    S  ->  D5                     DAT (or S) ->  D5
    +  ->  3V3                    VCC (or +) ->  3V3
    -  ->  G                      GND (or -) ->  G

  Before uploading: copy secrets.example.h to secrets.h and fill it in.
*/

// ---------- Which sensor? ----------
// 0 = DHT11 (the blue one you have now - for testing only, it reads whole degrees)
// 1 = DS18B20 (the accurate one, from Amazon)
#define USE_DS18B20 0

#include <ESP8266WiFi.h>
#include <ESP8266HTTPClient.h>
#include "secrets.h"            // WIFI_NAME, WIFI_PASSWORD, SERVER_URL, SENSOR_KEY (not in GitHub)

#if USE_DS18B20
  #include <OneWire.h>
  #include <DallasTemperature.h>
  OneWire oneWire(D5);
  DallasTemperature ds18b20(&oneWire);
  const char* SENSOR_NAME = "ds18b20";
#else
  #include <DHT.h>
  DHT dht(D5, DHT11);
  const char* SENSOR_NAME = "dht11";
#endif

// ---------- Settings ----------
const unsigned long SEND_EVERY_MS = 30000;   // 30 seconds
// If the sensor reads a little high or low compared with a good thermometer,
// put the difference here. Example: it reads 0.4 too high -> -0.4
const float TEMP_OFFSET = 0.0;

unsigned long lastSend = 0;
bool firstSend = true;


void setup() {
  Serial.begin(115200);
  Serial.println();
  Serial.println("Heating Hub room sensor starting");

  pinMode(LED_BUILTIN, OUTPUT);
  digitalWrite(LED_BUILTIN, HIGH);          // on the D1 mini, HIGH = light OFF

#if USE_DS18B20
  ds18b20.begin();
  ds18b20.setResolution(12);                // finest steps: 0.0625 °C
#else
  dht.begin();
#endif

  WiFi.mode(WIFI_STA);                      // join the home Wi-Fi (don't make its own)
  WiFi.setAutoReconnect(true);              // if the router restarts, join again by itself
  WiFi.begin(WIFI_NAME, WIFI_PASSWORD);
}


// Read the temperature. Returns NAN ("not a number") if the reading failed.
float readTemperature() {
#if USE_DS18B20
  ds18b20.requestTemperatures();
  float temp = ds18b20.getTempCByIndex(0);
  // -127 means "no sensor found". 85 is what it says before its first real reading.
  if (temp == DEVICE_DISCONNECTED_C || temp == 85.0) return NAN;
#else
  float temp = dht.readTemperature();
#endif
  if (isnan(temp)) return NAN;
  return temp + TEMP_OFFSET;
}


// Send one reading to Heating Hub. Returns true if the server said OK.
bool sendTemperature(float temp) {
  WiFiClient client;
  HTTPClient http;
  if (!http.begin(client, String(SERVER_URL) + "/api/room")) return false;

  http.setTimeout(5000);                    // don't wait more than 5 seconds
  http.addHeader("Content-Type", "application/json");
  http.addHeader("X-Sensor-Key", SENSOR_KEY);

  // The message looks like: {"temp":20.44,"sensor":"ds18b20"}
  String body = String("{\"temp\":") + String(temp, 2) + ",\"sensor\":\"" + SENSOR_NAME + "\"}";
  int code = http.POST(body);
  if (code != 200) {
    Serial.printf("Server answered %d: %s\n", code, http.getString().c_str());
  }
  http.end();
  return code == 200;
}


void blink() {
  digitalWrite(LED_BUILTIN, LOW);           // light on
  delay(80);
  digitalWrite(LED_BUILTIN, HIGH);          // light off
}


void loop() {
  // millis() counts milliseconds since the board started.
  // Subtracting like this still works when millis() rolls over (after about 49 days).
  if (!firstSend && millis() - lastSend < SEND_EVERY_MS) {
    delay(100);
    return;
  }

  if (WiFi.status() != WL_CONNECTED) {
    Serial.println("Waiting for Wi-Fi...");
    delay(1000);
    return;
  }

  firstSend = false;
  lastSend = millis();

  float temp = readTemperature();
  if (isnan(temp)) {
    Serial.println("Couldn't read the sensor - check the wiring");
    return;
  }

  Serial.printf("Room %.2f C -> ", temp);
  if (sendTemperature(temp)) {
    Serial.println("sent OK");
    blink();
  } else {
    Serial.println("not sent (is the server running? is SERVER_URL right?)");
  }
}
