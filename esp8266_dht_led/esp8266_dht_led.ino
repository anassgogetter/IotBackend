#include <ESP8266WiFi.h>
#include <PubSubClient.h>
#include <DHT.h>
#include "secrets.h" // Local file; Git ignores it so credentials stay private.

const uint16_t MQTT_PORT = 1883;

// Keep these topic names in sync with Django's config/settings.py.
const char* TOPIC_SENSOR = "sensors/esp8266-001/dht11";
const char* TOPIC_LED = "devices/esp8266-001/cmd/led";

// DHT DATA connects to D1 (NodeMCU GPIO5).
#define DHT_PIN D1
#define DHT_TYPE DHT11

// NodeMCU's built-in LED is normally active-low: LOW is on, HIGH is off.
#define LED_PIN LED_BUILTIN

WiFiClient wifiClient;
PubSubClient mqttClient(wifiClient);
DHT dht(DHT_PIN, DHT_TYPE);

unsigned long lastPublishMs = 0;
const unsigned long PUBLISH_INTERVAL_MS = 5000;

void connectWifi() {
  WiFi.mode(WIFI_STA);
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
  Serial.print("Connecting to Wi-Fi");
  while (WiFi.status() != WL_CONNECTED) {
    delay(500);
    Serial.print('.');
  }
  Serial.println("\nWi-Fi connected");
  Serial.print("ESP8266 IP: ");
  Serial.println(WiFi.localIP());
}

// The broker calls this when Django publishes an LED command.
void onMqttMessage(char* topic, byte* payload, unsigned int length) {
  String command;
  for (unsigned int i = 0; i < length; i++) command += (char)payload[i];
  command.trim();
  command.toUpperCase();

  Serial.print("MQTT command on ");
  Serial.print(topic);
  Serial.print(": ");
  Serial.println(command);

  if (String(topic) == TOPIC_LED && command == "ON") {
    digitalWrite(LED_PIN, LOW);
  } else if (String(topic) == TOPIC_LED && command == "OFF") {
    digitalWrite(LED_PIN, HIGH);
  }
}

void connectMqtt() {
  while (!mqttClient.connected()) {
    // Use a unique client ID so two ESP boards do not disconnect each other.
    String clientId = "ESP8266-DHT-" + String(ESP.getChipId(), HEX);
    Serial.print("Connecting to MQTT... ");
    if (mqttClient.connect(clientId.c_str())) {
      Serial.println("connected");
      mqttClient.subscribe(TOPIC_LED);
      Serial.print("Subscribed to: ");
      Serial.println(TOPIC_LED);
    } else {
      Serial.print("failed, state=");
      Serial.println(mqttClient.state());
      delay(2000);
    }
  }
}

void setup() {
  Serial.begin(115200);
  pinMode(LED_PIN, OUTPUT);
  digitalWrite(LED_PIN, HIGH); // Start with the built-in LED off.
  dht.begin();
  connectWifi();
  mqttClient.setServer(MQTT_SERVER, MQTT_PORT);
  mqttClient.setCallback(onMqttMessage);
  connectMqtt();
}

void loop() {
  if (WiFi.status() != WL_CONNECTED) connectWifi();
  if (!mqttClient.connected()) connectMqtt();
  mqttClient.loop(); // Maintain MQTT and receive LED commands.

  const unsigned long now = millis();
  if (now - lastPublishMs >= PUBLISH_INTERVAL_MS) {
    lastPublishMs = now;
    const float humidity = dht.readHumidity();
    const float temperature = dht.readTemperature();
    if (isnan(humidity) || isnan(temperature)) {
      Serial.println("DHT11 read failed; check power, ground, and D1 data wire.");
      return;
    }

    // Django reads these JSON keys; its server adds the timestamp.
    char payload[80];
    snprintf(payload, sizeof(payload),
             "{\"temperature\":%.1f,\"humidity\":%.1f}", temperature, humidity);
    const bool sent = mqttClient.publish(TOPIC_SENSOR, payload);
    Serial.print("Published ");
    Serial.print(payload);
    Serial.println(sent ? " (OK)" : " (failed)");
  }
  yield(); // Let the ESP8266 network stack run.
}
