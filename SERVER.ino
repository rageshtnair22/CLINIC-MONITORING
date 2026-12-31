
#include <WiFi.h>
#include <WiFiManager.h>
#include <WiFiClientSecure.h>
#include <HTTPClient.h>
#include <PZEM004Tv30.h>
#include <math.h>

// =====================================
// DENTAL COMPRESSOR MONITOR
// ESP32 DEVKIT V1 + PZEM-004T
// =====================================

// Server configuration
const char* SERVER_URL =
"https://express-vacuum-replacing-southern.trycloudflare.com/api/data";

// Must match KEY in server.py
const char* API_KEY = "change-this-key";

// ESP32 UART2 pins
#define PZEM_RX 16
#define PZEM_TX 17

// PZEM communication
PZEM004Tv30 pzem(Serial2, PZEM_RX, PZEM_TX);

// Device configuration
char branch[24] = "Hail";
char room[5] = "1";

// Timing
unsigned long lastSend = 0;
const unsigned long SEND_INTERVAL = 2000;

// WiFi
WiFiManager wm;

// =====================================
// SETUP
// =====================================

void setup() {

  Serial.begin(115200);
  delay(1000);

  Serial.println();
  Serial.println("DENTAL COMPRESSOR MONITOR");
  Serial.println("ESP32 STARTING...");

  // Configuration portal
  WiFiManagerParameter branchField(
    "branch", "Branch Name", branch, 23
  );

  WiFiManagerParameter roomField(
    "room", "Clinic Number", room, 4
  );

  wm.addParameter(&branchField);
  wm.addParameter(&roomField);

  wm.setConfigPortalTimeout(0);

  Serial.println("Connecting WiFi...");

  if (!wm.autoConnect("Dental-ESP32-Setup")) {
    Serial.println("WiFi connection failed");
    ESP.restart();
  }

  strncpy(branch, branchField.getValue(), sizeof(branch)-1);
  branch[sizeof(branch)-1] = '\0';

  strncpy(room, roomField.getValue(), sizeof(room)-1);
  room[sizeof(room)-1] = '\0';

  Serial.println("WiFi CONNECTED");
  Serial.print("IP: ");
  Serial.println(WiFi.localIP());

  Serial.print("Branch: ");
  Serial.println(branch);

  Serial.print("Clinic: ");
  Serial.println(room);

  Serial.println("PZEM UART2 READY");
}

// =====================================
// WIFI RECONNECTION
// =====================================

void reconnectWiFi() {

  if (WiFi.status() != WL_CONNECTED) {

    Serial.println("WiFi disconnected. Reconnecting...");

    WiFi.reconnect();
  }
}

// =====================================
// SEND DATA TO SERVER
// =====================================

void sendToServer(float voltage, float current,
                  float power, float energy) {

  if (WiFi.status() != WL_CONNECTED) {
    return;
  }

  WiFiClientSecure client;

  // Testing only: skips certificate verification.
  // Replace with certificate validation before production.
  client.setInsecure();

  HTTPClient http;

  if (!http.begin(client, SERVER_URL)) {
    Serial.println("Server connection failed");
    return;
  }

  http.setTimeout(10000);

  http.addHeader("Content-Type", "application/json");
  http.addHeader("X-Key", API_KEY);

  String json = "{";
  json += "\"branch\":\"" + String(branch) + "\",";
  json += "\"room\":" + String(atoi(room)) + ",";
  json += "\"comp_volts\":" + String(voltage, 2) + ",";
  json += "\"comp_amps\":" + String(current, 2) + ",";
  json += "\"simulated\":false,";
  json += "\"valve\":false";
  json += "}";

  int response = http.POST(json);

  Serial.print("Server HTTP Response: ");
  Serial.println(response);

  if (response > 0) {
    Serial.print("Server Reply: ");
    Serial.println(http.getString());
  }

  http.end();
}

// =====================================
// MAIN LOOP
// =====================================

void loop() {

  reconnectWiFi();

  if (millis() - lastSend >= SEND_INTERVAL) {

    lastSend = millis();

    float voltage = pzem.voltage();
    float current = pzem.current();
    float power = pzem.power();
    float energy = pzem.energy();

    Serial.println();
    Serial.println("----- COMPRESSOR DATA -----");

    if (isnan(voltage) || isnan(current)) {

      Serial.println("PZEM READ ERROR");
      Serial.println("Check PZEM wiring and communication.");

      return;
    }

    Serial.print("Voltage: ");
    Serial.print(voltage);
    Serial.println(" V");

    Serial.print("Current: ");
    Serial.print(current);
    Serial.println(" A");

    Serial.print("Power: ");
    Serial.print(power);
    Serial.println(" W");

    Serial.print("Energy: ");
    Serial.print(energy);
    Serial.println(" kWh");

    sendToServer(voltage, current, power, energy);
  }

  delay(10);
}
