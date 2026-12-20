from datetime import date, datetime, timezone
from unittest.mock import patch

from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from .models import Dht11


@override_settings(TIME_ZONE="UTC")
class ScreenAPITests(TestCase):
    today = date(2026, 12, 20)

    @classmethod
    def setUpTestData(cls):
        cls.create_reading(20, 50, datetime(2026, 12, 19, 23, tzinfo=timezone.utc))
        cls.create_reading(22, 52, datetime(2026, 12, 20, 9, 5, tzinfo=timezone.utc))
        cls.create_reading(24, 54, datetime(2026, 12, 20, 9, 55, tzinfo=timezone.utc))
        cls.create_reading(28, 70, datetime(2026, 12, 20, 10, tzinfo=timezone.utc))

    @staticmethod
    def create_reading(temperature, humidity, at):
        reading = Dht11.objects.create(temperature=temperature, humidity=humidity)
        Dht11.objects.filter(pk=reading.pk).update(date=at)

    def setUp(self):
        self.client = APIClient()
        self.clock = patch("sensors.mobile_api.timezone.localdate", return_value=self.today)
        self.clock.start()
        self.addCleanup(self.clock.stop)

    def test_accueil_latest_and_hourly_chart(self):
        response = self.client.get("/api/accueil/")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["latest"]["temperature"], 28)
        self.assertEqual(data["latest"]["humidity"], 70)
        self.assertEqual(data["device"]["status"], "unknown")
        self.assertEqual(data["conditions"], {"temperature": "hot", "humidity": "damp"})
        self.assertEqual([row["hour"] for row in data["chart"]], ["09:00", "10:00"])
        self.assertEqual(data["chart"][0]["temperature"], 23)
        self.assertEqual(data["chart"][0]["humidity"], 53)
        self.assertEqual(data["chart"][0]["count"], 2)

    def test_dashboard_extrema_are_from_selected_day(self):
        data = self.client.get("/api/dashboard/data/").json()
        self.assertEqual(data["summary"]["count"], 3)
        self.assertEqual(data["summary"]["temperature"], {"min": 22, "max": 28, "average": 24.7})
        self.assertEqual(data["summary"]["humidity"]["max"], 70)

        yesterday = self.client.get("/api/dashboard/data/", {"date": "2026-12-19"}).json()
        self.assertEqual(yesterday["summary"]["count"], 1)
        self.assertEqual(yesterday["summary"]["temperature"]["min"], 20)
        self.assertEqual(yesterday["latest"]["temperature"], 28)

    def test_history_filters_and_pagination(self):
        data = self.client.get("/api/historique/", {"period": "today", "limit": 1}).json()
        self.assertEqual(data["summary"]["count"], 3)
        self.assertEqual(data["data"][0]["temperature"], 28)
        self.assertEqual(data["next_offset"], 1)

        page = self.client.get("/api/historique/", {"period": "today", "offset": 1, "limit": 2}).json()
        self.assertEqual([row["temperature"] for row in page["data"]], [24, 22])
        self.assertIsNone(page["next_offset"])
        beyond = self.client.get("/api/historique/", {"offset": 10**30}).json()
        self.assertEqual(beyond["data"], [])
        self.assertIsNone(beyond["next_offset"])

        for query in ({"period": "yesterday"}, {"date": "2026-12-19"}):
            response = self.client.get("/api/historique/", query)
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json()["summary"]["count"], 1)

        for period in ("7d", "30d"):
            self.assertEqual(
                self.client.get("/api/historique/", {"period": period}).json()["summary"]["count"], 4,
            )

    def test_dates_and_legacy_routes(self):
        self.assertEqual(
            self.client.get("/api/historique/dates/").json()["dates"],
            ["2026-12-20", "2026-12-19"],
        )
        self.assertIn("dashboard", self.client.get("/api/").json())
        self.assertIn("documentation", self.client.get("/api/").json())
        self.assertEqual(self.client.get("/api/dashboard/").status_code, 200)
        self.assertEqual(self.client.get("/list/").status_code, 200)

    def test_invalid_parameters(self):
        for query in (
            {"period": "invalid"},
            {"date": "2026-02-30"},
            {"date": "9999-12-31"},
            {"date": "0001-01-01"},
            {"date": "2026-12-19", "period": "today"},
            {"limit": 0},
            {"limit": 101},
            {"offset": -1},
        ):
            self.assertEqual(self.client.get("/api/historique/", query).status_code, 400)

    def test_history_default_and_maximum_page_size(self):
        rows = Dht11.objects.bulk_create([
            Dht11(temperature=22, humidity=50) for _ in range(101)
        ])
        Dht11.objects.filter(pk__in=[row.pk for row in rows]).update(
            date=datetime(2026, 12, 20, 11, tzinfo=timezone.utc),
        )
        first = self.client.get("/api/historique/").json()
        self.assertEqual(first["limit"], 100)
        self.assertEqual(len(first["data"]), 100)
        self.assertEqual(first["summary"]["count"], 104)
        self.assertEqual(first["next_offset"], 100)
        second = self.client.get("/api/historique/", {"offset": 100}).json()
        self.assertEqual(len(second["data"]), 4)
        self.assertIsNone(second["next_offset"])

    def test_api_documentation(self):
        response = self.client.get("/api/docs/")
        self.assertContains(response, "Documentation API IoTBackend")
        self.assertContains(response, "/api/accueil/")
        self.assertContains(response, "/api/dashboard/data/")
        self.assertContains(response, "/api/historique/")
        self.assertContains(response, "/api/historique/dates/")
        self.assertContains(response, "next_offset")
        self.assertContains(response, "100 mesures")


    def test_empty_database(self):
        Dht11.objects.all().delete()
        accueil = self.client.get("/api/accueil/").json()
        self.assertIsNone(accueil["latest"])
        self.assertEqual(accueil["chart"], [])
        dashboard = self.client.get("/api/dashboard/data/").json()
        self.assertEqual(dashboard["summary"]["count"], 0)
        self.assertIsNone(dashboard["summary"]["temperature"]["min"])
        history = self.client.get("/api/historique/").json()
        self.assertEqual(history["data"], [])
        self.assertIsNone(history["summary"]["humidity"]["average"])
