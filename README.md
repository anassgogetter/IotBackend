# IoTBackend — DHT11 MQTT project

This project receives DHT11 readings from an ESP8266 through Mosquitto MQTT, stores them in SQLite through Django, and provides a dashboard with buttons that send LED commands back to the ESP8266.

```text
Sensor data: ESP8266 → Mosquitto → Django subscriber → SQLite → dashboard
LED command: dashboard → Django → Mosquitto → ESP8266 → built-in LED
```

Mosquitto is the MQTT broker. Devices publish messages to topics; the broker forwards each message to clients subscribed to that topic. This project uses MQTT for regular sensor messages and for commands from Django to the board.

## Topics and message format

| Purpose | Topic | Example message |
| --- | --- | --- |
| Temperature and humidity | `sensors/esp8266-001/dht11` | `{"temperature":22.5,"humidity":48.0}` |
| LED command | `devices/esp8266-001/cmd/led` | `ON` or `OFF` |

The Django subscriber listens to `sensors/+/dht11`. The `+` matches one topic level, so the subscriber accepts `sensors/test/dht11` for a PC simulation and `sensors/esp8266-001/dht11` from the board.

## Requirements

- Windows 10/11, Python 3.10 or newer, and VS Code (or another editor with a terminal).
- Mosquitto MQTT broker installed on the PC.
- For hardware: Arduino IDE, ESP8266 board support, a NodeMCU/ESP8266, DHT11 module, and jumper wires.
- For hardware: Arduino libraries **PubSubClient**, **DHT sensor library**, and **Adafruit Unified Sensor**.

## 1. Get the project and create Python environment

Open the project folder in VS Code. In **Terminal → New Terminal**, make sure the prompt is inside the folder containing `manage.py`.

Create a virtual environment and install the listed packages:

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

If `py -3` is not available, use the full path to your installed Python executable in the first command. Then create this project's database tables and check Django:

```powershell
.\.venv\Scripts\python.exe manage.py migrate
.\.venv\Scripts\python.exe manage.py check
```

The database file `db.sqlite3` is created locally and is not part of the Git repository.

## 2. Install and check Mosquitto

Download Mosquitto for Windows from [mosquitto.org/download](https://mosquitto.org/download/). During setup, install it as a Windows service and add its commands to PATH if those options are offered.

Check the service and port in PowerShell:

```powershell
Get-Service mosquitto
netstat -an | findstr 1883
```

For PC-only tests, a listener at `127.0.0.1:1883` is enough. For the ESP8266, Mosquitto must accept a connection on the PC's Wi-Fi network address. On a trusted private lab/home network only, open `C:\Program Files\Mosquitto\mosquitto.conf` as Administrator and add:

```text
listener 1883 0.0.0.0
allow_anonymous true
```

Restart the service from an Administrator PowerShell:

```powershell
net stop mosquitto
net start mosquitto
```

Then check that `netstat -an | findstr 1883` shows `0.0.0.0:1883` with `LISTENING`. If Windows Firewall needs a rule, allow inbound TCP port `1883` on the **Private** profile only. Do not enable this anonymous listener or a firewall rule on public Wi-Fi or for internet access. Use a network you trust and control, such as your home network or personal hotspot.

## 3. Run Django and its MQTT subscriber

Keep the Mosquitto service running. Open two VS Code terminals in the project folder.

**Terminal 1 — Django web server:**

```powershell
.\.venv\Scripts\python.exe manage.py runserver
```

**Terminal 2 — MQTT subscriber:**

```powershell
.\.venv\Scripts\python.exe manage.py mqtt_subscriber
```

The subscriber should say it connected and subscribed to `sensors/+/dht11`. Leave both terminals running. Open the dashboard at [http://127.0.0.1:8000/api/dashboard/](http://127.0.0.1:8000/api/dashboard/). It refreshes the displayed database data every two seconds.

## 4. Test MQTT without hardware

Open a third terminal and publish a simulated reading:

```powershell
$sample = '{"temperature":25.0,"humidity":40}'
& "C:\Program Files\Mosquitto\mosquitto_pub.exe" -h 127.0.0.1 -t sensors/test/dht11 -m $sample
```

The subscriber should print `Saved reading ...`. Refresh the dashboard or visit [http://127.0.0.1:8000/list/](http://127.0.0.1:8000/list/) and check for `25.0` and `40.0`.

To test that Django publishes LED commands, listen in another terminal:

```powershell
& "C:\Program Files\Mosquitto\mosquitto_sub.exe" -h 127.0.0.1 -t devices/esp8266-001/cmd/led -v
```

Click **LED ON** and **LED OFF** on the dashboard. The listener should display each command. Without an ESP connected, this confirms the messages were published but cannot turn on a physical LED.

## 5. Configure the Arduino sketch privately

The example sketch is [esp8266_dht_led/esp8266_dht_led.ino](esp8266_dht_led/esp8266_dht_led.ino). Its settings are kept in a separate local file so Wi-Fi credentials are not committed:

1. Copy `esp8266_dht_led/secrets.example.h` to `esp8266_dht_led/secrets.h`.
2. In `secrets.h`, set your Wi-Fi name, Wi-Fi password, and the PC's current Wi-Fi IPv4 address.
3. Keep `secrets.h` private. Git ignores it. Do not paste it into chat or commit it.

For example, if your PC's current IPv4 address is `192.168.1.43`, set `MQTT_SERVER` to that address only—no `http://` and no `/post/`. Do not use `127.0.0.1` in the sketch; that address would refer to the ESP8266 itself. The PC and ESP8266 must join the same trusted 2.4 GHz Wi-Fi network.

In Arduino IDE, install/select ESP8266 board support and install **PubSubClient**, **DHT sensor library**, and **Adafruit Unified Sensor**. Select the correct board and USB port.

Wire a DHT11 module as follows (check the labels on your module because pin order can vary):

| DHT11 module | NodeMCU |
| --- | --- |
| VCC / + | 3V3 |
| GND / − | GND |
| DATA / OUT | D1 (GPIO5) |

Upload the sketch and open **Tools → Serial Monitor** at **115200 baud**. It should report Wi-Fi connection, an ESP8266 IP address, MQTT connection, and a JSON reading every five seconds. The built-in LED is usually active-low: LOW means on and HIGH means off. Click the dashboard buttons to test the physical LED.

If the PC's Wi-Fi IP changes, update `MQTT_SERVER` in your local `secrets.h` and upload the sketch again.

## How the code pieces fit together

1. `sensors/management/commands/mqtt_subscriber.py` subscribes to the sensor topic, parses JSON, and creates a database row.
2. `sensors/models.py` defines the temperature, humidity, and timestamp fields. Django creates the timestamp.
3. `sensors/views.py` returns readings to the dashboard and publishes LED commands to Mosquitto.
4. `sensors/templates/sensors/dashboard.html` refreshes the display and sends button commands to Django.
5. `esp8266_dht_led/esp8266_dht_led.ino` publishes DHT11 readings and subscribes to the LED command topic.

## Common problems

- **`PubSubClient.h` or `DHT.h` missing:** install the corresponding Arduino library in Library Manager.
- **Invalid JSON:** use the PowerShell `$sample` variable exactly as shown above so the double quotes reach Mosquitto intact.
- **No new dashboard row:** check that the broker and Django subscriber are running. Read the subscriber terminal for `Saved reading` or an error.
- **ESP connects to Wi-Fi but MQTT reports `state=-2`:** check the current PC IP in `secrets.h`, confirm Mosquitto listens on `0.0.0.0:1883`, and check that Windows Firewall allows TCP `1883` on the Private network. Some guest networks block device-to-device traffic.
- **Garbled startup text:** ESP8266 boot messages can use a different baud rate; the sketch's own Serial Monitor output should be readable at 115200 baud.
- **Sensor read error:** check DHT11 power, ground, and DATA on D1.
- **LED does not respond:** confirm the ESP says it subscribed to `devices/esp8266-001/cmd/led` and that both Django and the ESP are connected to the same broker.

## Share with a friend

Your friend can clone the repository, open the cloned folder, follow sections 1–4, and create their own `esp8266_dht_led/secrets.h` from the example before uploading hardware code. For a private GitHub repository, add your friend as a collaborator so they can clone it. The repository should not contain `.venv`, SQLite data, or Wi-Fi credentials.
