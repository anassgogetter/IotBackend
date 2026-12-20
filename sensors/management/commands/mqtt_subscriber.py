"""Listen for DHT11 MQTT messages and save valid readings in SQLite."""

import json

import paho.mqtt.client as mqtt
from django.conf import settings
from django.core.management.base import BaseCommand

from sensors.models import Dht11


class Command(BaseCommand):
    help = "Subscribe to DHT11 MQTT messages and save them to the database."

    def handle(self, *args, **options):
        def on_connect(client, userdata, flags, reason_code, properties):
            if reason_code == 0:
                client.subscribe(settings.MQTT_TOPIC_DHT, qos=1)
                self.stdout.write(
                    self.style.SUCCESS(
                        f"MQTT connected; subscribed to {settings.MQTT_TOPIC_DHT}"
                    )
                )
            else:
                self.stderr.write(f"MQTT connection failed: {reason_code}")

        def on_message(client, userdata, message):
            try:
                # Expected payload: {"temperature": 22.5, "humidity": 48.0}
                payload = json.loads(message.payload.decode("utf-8"))
                temperature = float(payload["temperature"])
                humidity = float(payload["humidity"])
                row = Dht11.objects.create(
                    temperature=temperature,
                    humidity=humidity,
                )
                self.stdout.write(
                    f"Saved reading #{row.id}: {temperature} C, {humidity}% "
                    f"from {message.topic}"
                )
            except (UnicodeDecodeError, json.JSONDecodeError, KeyError, TypeError, ValueError) as exc:
                self.stderr.write(f"Ignored invalid MQTT message: {exc}")

        # MQTT 2.x callback API: on_connect receives reason_code and properties.
        client = mqtt.Client(
            callback_api_version=mqtt.CallbackAPIVersion.VERSION2,
            client_id="django-sensors-subscriber",
        )
        client.on_connect = on_connect
        client.on_message = on_message

        self.stdout.write(
            f"Connecting to Mosquitto at {settings.MQTT_HOST}:{settings.MQTT_PORT}..."
        )
        try:
            client.connect(settings.MQTT_HOST, settings.MQTT_PORT, keepalive=60)
            self.stdout.write("Press Ctrl+C to stop the subscriber.")
            client.loop_forever()
        except KeyboardInterrupt:
            self.stdout.write("\nSubscriber stopped.")
        finally:
            client.disconnect()
