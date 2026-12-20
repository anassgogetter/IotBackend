from django.urls import path
from .api import list_measurements, CreateMeasurement
from .accounts_api import (
    login, logout, profile, change_password, AdminClientListCreate, AdminClientDetail,
    OperatorListCreate, OperatorDetail, AccuseReceptionListCreate, AccuseReceptionDetail,
)
from .mobile_api import api_index, accueil, dashboard_data, historique, historical_dates
from .views import api_docs, dashboard, measurements_json, led_command

urlpatterns = [
    path("api/", api_index, name="api-index"),
    path("api/docs/", api_docs, name="api-docs"),
    path("api/auth/login/", login, name="api-login"),
    path("api/auth/logout/", logout, name="api-logout"),
    path("api/auth/me/", profile, name="api-profile"),
    path("api/auth/change-password/", change_password, name="api-change-password"),
    path("api/dev/adminclients/", AdminClientListCreate.as_view(), name="api-adminclient-list"),
    path("api/dev/adminclients/<int:pk>/", AdminClientDetail.as_view(), name="api-adminclient-detail"),
    path("api/admin/operateurs/", OperatorListCreate.as_view(), name="api-operator-list"),
    path("api/admin/operateurs/<int:pk>/", OperatorDetail.as_view(), name="api-operator-detail"),
    path("api/accuses/", AccuseReceptionListCreate.as_view(), name="api-accuses"),
    path("api/accuses/<int:pk>/", AccuseReceptionDetail.as_view(), name="api-accuse-detail"),
    path("api/accueil/", accueil, name="api-accueil"),
    path("api/dashboard/data/", dashboard_data, name="api-dashboard-data"),
    path("api/historique/", historique, name="api-historique"),
    path("api/historique/dates/", historical_dates, name="api-historique-dates"),
    path("list/", list_measurements, name="measurement-list"),
    path("post/", CreateMeasurement.as_view(), name="measurement-create"),
    # Keep the dashboard URL used in the teacher's MQTT handout.
    path("api/dashboard/", dashboard, name="mqtt-dashboard"),
    path("api/measurements/", measurements_json, name="mqtt-measurements"),
    path("api/devices/<str:device_id>/led/", led_command, name="mqtt-led-command"),
]
