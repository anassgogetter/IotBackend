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

## 6. API JSON pour l'application React Native

Documentation complète : [http://127.0.0.1:8000/api/docs/](http://127.0.0.1:8000/api/docs/).

Les routes GET utilisent les mesures enregistrées dans SQLite, y compris les mesures reçues via MQTT. L'index [http://127.0.0.1:8000/api/](http://127.0.0.1:8000/api/) permet de découvrir les endpoints. Les routes proposent aussi l'interface navigable de Django REST Framework. Pour obtenir uniquement le JSON, envoyer l'en-tête HTTP `Accept: application/json` ou ajouter `?format=json`.

| Écran | Endpoint GET | Données |
| --- | --- | --- |
| Accueil | `/api/accueil/` | Dernière mesure, informations du capteur, catégories et graphique du jour |
| Dashboard | `/api/dashboard/data/` | Données de l'accueil, minimum, maximum et moyenne du jour |
| Historique | `/api/historique/?period=today` | Mesures filtrées, nombre total et statistiques |
| Calendrier | `/api/historique/dates/` | Jours contenant des mesures |

Les dates sont exprimées au format ISO 8601. Les jours correspondent au fuseau `Africa/Casablanca` configuré dans Django. Les températures sont en degrés Celsius et l'humidité en pourcentage.

### Accueil

`GET /api/accueil/` renvoie toujours la dernière mesure disponible. Le tableau `chart` contient les moyennes par heure, dans l'ordre chronologique, pour les deux onglets du graphique. Son champ `count` indique le nombre de mesures de l'heure. Il est possible de sélectionner un jour avec `/api/accueil/?date=2026-10-01`.

Exemple réel issu du jeu de démonstration (graphique abrégé aux deux premières heures) :

```json
{
  "date": "2026-12-20",
  "device": {
    "id": "esp8266-001",
    "name": "ESP8266",
    "status": "unknown",
    "last_measurement_at": "2026-12-20T18:00:00Z"
  },
  "latest": {
    "id": 2235,
    "temperature": 21.7,
    "humidity": 52.1,
    "date": "2026-12-20T18:00:00Z"
  },
  "conditions": {
    "temperature": "comfortable",
    "humidity": "comfortable"
  },
  "chart": [
    {"date": "2026-12-20T00:00:00+00:00", "hour": "00:00", "temperature": 19.0, "humidity": 60.8, "count": 1},
    {"date": "2026-12-20T01:00:00+00:00", "hour": "01:00", "temperature": 18.6, "humidity": 60.2, "count": 1}
  ]
}
```

Les catégories sont destinées aux étiquettes d'affichage : température `cool` sous 18 °C, `hot` à partir de 27 °C, sinon `comfortable` ; humidité `dry` sous 40 %, `damp` à partir de 65 %, sinon `comfortable`. Le statut du capteur est `unknown` car la table des mesures ne contient pas d'état de connexion MQTT. Les données de démonstration ne permettent donc pas de confirmer une connexion physique.

### Dashboard

`GET /api/dashboard/data/` renvoie les mêmes champs que l'accueil ainsi qu'un objet `summary` calculé sur les mesures du jour. Le paramètre `date=YYYY-MM-DD` permet de choisir un autre jour pour le graphique et les statistiques. Les cartes max/min utilisent `summary.temperature` et `summary.humidity`.

Exemple du champ `summary` réellement retourné :

```json
{
  "count": 19,
  "temperature": {"min": 18.3, "max": 22.5, "average": 20.4},
  "humidity": {"min": 49.8, "max": 61.7, "average": 55.6}
}
```

Le tableau `chart` sert aux deux onglets indépendants : température et humidité. La moyenne horaire utilise uniquement les mesures disponibles durant cette heure.

### Historique

Filtres de période :

- Aujourd'hui : `/api/historique/?period=today`
- Hier : `/api/historique/?period=yesterday`
- 7 jours calendaires (aujourd'hui inclus) : `/api/historique/?period=7d`
- 30 jours calendaires (aujourd'hui inclus) : `/api/historique/?period=30d`
- Date précise : `/api/historique/?date=2026-10-01`

Exemple réel pour `GET /api/historique/?period=yesterday&limit=2` :

```json
{
  "period": "yesterday",
  "start_date": "2026-12-19",
  "end_date": "2026-12-19",
  "summary": {
    "count": 24,
    "temperature": {"min": 18.3, "max": 22.9, "average": 20.6},
    "humidity": {"min": 49.6, "max": 61.8, "average": 55.5}
  },
  "limit": 2,
  "offset": 0,
  "next_offset": 2,
  "data": [
    {"id": 2216, "temperature": 19.5, "humidity": 59.7, "date": "2026-12-19T23:00:00Z"},
    {"id": 2215, "temperature": 20.1, "humidity": 57.3, "date": "2026-12-19T22:00:00Z"}
  ]
}
```

`data` contient les mesures individuelles, de la plus récente à la plus ancienne. La valeur `summary.count` est le nombre total de mesures de la période, indépendamment de la pagination. Le nombre de résultats par requête est limité à 100 par défaut et au maximum. Si `next_offset` est non nul, demander la page suivante en donnant cette valeur au paramètre `offset`. Les moyennes, minimums et maximums de la période sont arrondis à une décimale.

Pour remplir le calendrier, `GET /api/historique/dates/` renvoie les dates disponibles dans l'ordre décroissant :

```json
{"dates": ["2026-12-20", "2026-12-19", "2026-12-18"]}
```

Cet extrait ne contient que les trois premières dates. Lorsque la période ne contient aucune mesure, `data` et `chart` sont des listes vides, le total vaut zéro et les statistiques valent `null`. Si la base est vide, `latest` vaut également `null`. Un paramètre invalide renvoie HTTP 400.

Le dashboard HTML existant (`/api/dashboard/`), `/list/`, `/admin/` et `/api/measurements/` restent disponibles.

## 7. Comptes et accusés de réception

Le modèle User fourni par Django (table auth_user) conserve les identifiants et les mots de passe hachés. Le superutilisateur existant est réservé au développeur. Les groupes AdminClient et Operateur identifient les deux rôles de l'application mobile. La table sensors_operatorassignment relie chaque opérateur à son administrateur client. La table sensors_accusereception stocke l'identifiant de l'opérateur, le titre, le message et la date.

Procédure de mise en route :

1. Se connecter au Django Admin avec le compte développeur existant.
2. Ouvrir [http://127.0.0.1:8000/api/dev/adminclients/](http://127.0.0.1:8000/api/dev/adminclients/) dans le même navigateur pour créer un administrateur client avec une adresse e-mail et un mot de passe.
3. L'administrateur client se connecte via POST /api/auth/login/ et reçoit un jeton.
4. Il utilise POST /api/admin/operateurs/ pour créer ses propres opérateurs.
5. Les opérateurs se connectent via le même login et peuvent envoyer leurs accusés via POST /api/accuses/. L'administrateur client consulte les accusés de ses opérateurs avec GET /api/accuses/.

| Méthode | Endpoint | Accès |
| --- | --- | --- |
| GET, POST | /api/dev/adminclients/ | Développeur, session Django Admin |
| GET, PUT, PATCH, DELETE | /api/dev/adminclients/{id}/ | Développeur, session Django Admin |
| POST | /api/auth/login/ | AdminClient et Opérateur, e-mail + mot de passe |
| POST | /api/auth/logout/ | Compte mobile connecté |
| GET, PATCH | /api/auth/me/ | Profil mobile connecté |
| POST | /api/auth/change-password/ | Compte mobile connecté |
| GET, POST | /api/admin/operateurs/ | AdminClient et ses propres comptes |
| GET, PUT, PATCH, DELETE | /api/admin/operateurs/{id}/ | AdminClient et son opérateur |
| POST | /api/accuses/ | Opérateur connecté |
| GET | /api/accuses/ | AdminClient (ses opérateurs) ou Opérateur (ses propres accusés) |
| GET | /api/accuses/{id}/ | Lecture dans le périmètre du compte |

Les routes mobiles protégées attendent l'en-tête Authorization: Token suivi du jeton reçu à la connexion. Une modification de mot de passe ou d'e-mail révoque le jeton. La suppression d'un compte ayant des relations ou historiques est protégée (HTTP 409) ; PATCH is_active=false permet de désactiver ce compte. Les accusés de réception ne sont pas modifiables via les API.

Les paramètres et exemples de réponses sont détaillés dans [la documentation API](http://127.0.0.1:8000/api/docs/). Aucun compte client ni opérateur n'est créé automatiquement par les migrations.
