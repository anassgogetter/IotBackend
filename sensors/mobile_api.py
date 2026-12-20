"""Read-only JSON endpoints for the three React Native sensor screens."""

from datetime import date, datetime, time, timedelta, timezone as utc_timezone

from django.db.models import Avg, Count, Max, Min
from django.db.models.functions import TruncDate, TruncHour
from django.utils import timezone
from rest_framework import serializers
from rest_framework.decorators import api_view
from rest_framework.response import Response
from rest_framework.reverse import reverse

from .models import Dht11
from .serializers import DHT11Serializer


class DayQuery(serializers.Serializer):
    date = serializers.DateField(required=False)

    def validate_date(self, value):
        if value in (date.min, date.max):
            raise serializers.ValidationError("Date is outside the supported calendar range.")
        return value


class HistoryQuery(DayQuery):
    period = serializers.ChoiceField(
        choices=("today", "yesterday", "7d", "30d"), required=False,
    )
    limit = serializers.IntegerField(min_value=1, max_value=100, default=100)
    offset = serializers.IntegerField(min_value=0, default=0)

    def validate(self, attrs):
        if "date" in attrs and "period" in attrs:
            raise serializers.ValidationError("Use either date or period.")
        return attrs


def readings_between(start, end):
    """Filter by inclusive calendar dates in the project's local time zone."""
    start_at = timezone.make_aware(datetime.combine(start, time.min))
    end_at = timezone.make_aware(datetime.combine(end + timedelta(days=1), time.min))
    return Dht11.objects.filter(date__gte=start_at, date__lt=end_at)


def hourly_chart(rows):
    """Average readings within each hour, ordered from oldest to newest."""
    buckets = (
        rows.annotate(bucket=TruncHour("date", tzinfo=utc_timezone.utc))
        .values("bucket")
        .annotate(temperature=Avg("temperature"), humidity=Avg("humidity"), count=Count("id"))
        .order_by("bucket")
    )
    result = []
    for bucket in buckets:
        at = timezone.localtime(bucket["bucket"])
        result.append({
            "date": at.isoformat(),
            "hour": at.strftime("%H:%M"),
            "temperature": round(bucket["temperature"], 1),
            "humidity": round(bucket["humidity"], 1),
            "count": bucket["count"],
        })
    return result


def measurement_summary(rows):
    values = rows.aggregate(
        count=Count("id"),
        temperature_min=Min("temperature"),
        temperature_max=Max("temperature"),
        temperature_average=Avg("temperature"),
        humidity_min=Min("humidity"),
        humidity_max=Max("humidity"),
        humidity_average=Avg("humidity"),
    )
    summary = {"count": values["count"]}
    for metric in ("temperature", "humidity"):
        metric_summary = {}
        for field in ("min", "max", "average"):
            value = values[f"{metric}_{field}"]
            metric_summary[field] = round(value, 1) if value is not None else None
        summary[metric] = metric_summary
    return summary


def reading_conditions(reading):
    """Display categories used by the temperature and humidity cards."""
    if reading is None:
        return {"temperature": None, "humidity": None}
    if reading.temperature < 18:
        temperature = "cool"
    elif reading.temperature >= 27:
        temperature = "hot"
    else:
        temperature = "comfortable"
    if reading.humidity < 40:
        humidity = "dry"
    elif reading.humidity >= 65:
        humidity = "damp"
    else:
        humidity = "comfortable"
    return {"temperature": temperature, "humidity": humidity}


def screen_data(day, rows):
    latest = Dht11.objects.order_by("-date", "-id").first()
    latest_data = DHT11Serializer(latest).data if latest else None
    return {
        "date": day.isoformat(),
        "device": {
            "id": "esp8266-001",
            "name": "ESP8266",
            # Readings can be simulated; the database has no connection telemetry.
            "status": "unknown",
            "last_measurement_at": latest_data["date"] if latest_data else None,
        },
        "latest": latest_data,
        "conditions": reading_conditions(latest),
        "chart": hourly_chart(rows),
    }


@api_view(["GET"])
def api_index(request):
    return Response({
        "accueil": reverse("api-accueil", request=request),
        "dashboard": reverse("api-dashboard-data", request=request),
        "historique": reverse("api-historique", request=request),
        "dates": reverse("api-historique-dates", request=request),
        "documentation": reverse("api-docs", request=request),
        "login": reverse("api-login", request=request),
        "logout": reverse("api-logout", request=request),
        "profil": reverse("api-profile", request=request),
        "change_password": reverse("api-change-password", request=request),
        "adminclients": reverse("api-adminclient-list", request=request),
        "operateurs": reverse("api-operator-list", request=request),
        "accuses": reverse("api-accuses", request=request),
    })


@api_view(["GET"])
def accueil(request):
    """Latest measurement and hourly chart for the home screen."""
    query = DayQuery(data=request.query_params)
    query.is_valid(raise_exception=True)
    day = query.validated_data.get("date", timezone.localdate())
    return Response(screen_data(day, readings_between(day, day)))


@api_view(["GET"])
def dashboard_data(request):
    """Dashboard readings, hourly chart and extrema for the selected day."""
    query = DayQuery(data=request.query_params)
    query.is_valid(raise_exception=True)
    day = query.validated_data.get("date", timezone.localdate())
    rows = readings_between(day, day)
    data = screen_data(day, rows)
    data["summary"] = measurement_summary(rows)
    return Response(data)


@api_view(["GET"])
def historique(request):
    """Filtered measurement history, including averages and a bounded list."""
    query = HistoryQuery(data=request.query_params)
    query.is_valid(raise_exception=True)
    filters = query.validated_data
    today = timezone.localdate()
    period = filters.get("period", "today")

    if "date" in filters:
        start = end = filters["date"]
        period = "date"
    elif period == "yesterday":
        start = end = today - timedelta(days=1)
    else:
        end = today
        days = {"today": 1, "7d": 7, "30d": 30}[period]
        start = end - timedelta(days=days - 1)

    rows = readings_between(start, end)
    summary = measurement_summary(rows)
    offset = filters["offset"]
    limit = filters["limit"]
    page = []
    if offset < summary["count"]:
        page = rows.order_by("-date", "-id")[offset:offset + limit]
    next_offset = offset + limit if offset + limit < summary["count"] else None

    return Response({
        "period": period,
        "start_date": start.isoformat(),
        "end_date": end.isoformat(),
        "summary": summary,
        "limit": limit,
        "offset": offset,
        "next_offset": next_offset,
        "data": DHT11Serializer(page, many=True).data,
    })


@api_view(["GET"])
def historical_dates(request):
    """Dates containing at least one measurement, for the calendar picker."""
    dates = (
        Dht11.objects.annotate(day=TruncDate("date"))
        .values_list("day", flat=True)
        .distinct()
        .order_by("-day")
    )
    return Response({"dates": dates})
