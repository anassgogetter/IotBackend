from django.urls import path
from .api import list_measurements, CreateMeasurement
from .views import dashboard, measurements_json, led_command

urlpatterns = [
    path("list/", list_measurements, name="measurement-list"),
    path("post/", CreateMeasurement.as_view(), name="measurement-create"),
    # Keep the dashboard URL used in the teacher's MQTT handout.
    path("api/dashboard/", dashboard, name="mqtt-dashboard"),
    path("api/measurements/", measurements_json, name="mqtt-measurements"),
    path("api/devices/<str:device_id>/led/", led_command, name="mqtt-led-command"),
]
