"""Web pages and HTTP controls for the MQTT learning project."""

from django.conf import settings
from django.http import JsonResponse
from django.shortcuts import render
from django.utils.timezone import localtime
from django.views.decorators.http import require_GET, require_POST
import paho.mqtt.publish as mqtt_publish

from .models import Dht11


def dashboard(request):
    """Render a page whose JavaScript periodically fetches saved readings."""
    return render(request, "sensors/dashboard.html")


@require_GET
def measurements_json(request):
    """Return the latest saved sensor readings as JSON for the dashboard."""
    rows = Dht11.objects.order_by("-date")[:50]
    values = [
        {
            "temperature": row.temperature,
            "humidity": row.humidity,
            "date": localtime(row.date).strftime("%Y-%m-%d %H:%M:%S"),
        }
        for row in rows
    ]
    return JsonResponse({"data": values})


@require_POST
def led_command(request, device_id):
    """Publish an ON/OFF command for the ESP8266 to receive over MQTT."""
    state = request.POST.get("state", "").upper()
    if state not in {"ON", "OFF"}:
        return JsonResponse({"error": "state must be ON or OFF"}, status=400)

    topic = settings.MQTT_TOPIC_LED_FMT.format(device_id=device_id)
    try:
        # Do not retain commands: a past ON command should not replay after reboot.
        mqtt_publish.single(
            topic=topic,
            payload=state,
            hostname=settings.MQTT_HOST,
            port=settings.MQTT_PORT,
            qos=1,
            retain=False,
        )
    except OSError as exc:
        return JsonResponse({"error": f"Could not reach MQTT broker: {exc}"}, status=503)

    return JsonResponse({"device": device_id, "state": state, "topic": topic})


@require_GET
def api_docs(request):
    """Display the API contract and examples for the frontend developer."""
    return render(request, "sensors/api_docs.html")
