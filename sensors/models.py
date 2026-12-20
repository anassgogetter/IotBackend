from django.conf import settings
from django.db import models

class Dht11(models.Model):
    # Match the JSON keys sent by the ESP8266.
    temperature = models.FloatField()
    humidity = models.FloatField()
    # Django supplies the timestamp when the row is created.
    date = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.temperature} °C / {self.humidity} %"


class AccuseReception(models.Model):
    operator = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="accuses_reception",
    )
    title = models.CharField(max_length=150)
    message = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-created_at", "-id")
        verbose_name = "accusé de réception"
        verbose_name_plural = "accusés de réception"

    def __str__(self):
        return self.title


class OperatorAssignment(models.Model):
    operator = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="operator_assignment",
    )
    admin_client = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="managed_operators",
    )

    class Meta:
        verbose_name = "affectation opérateur"
        verbose_name_plural = "affectations opérateurs"

    def __str__(self):
        return f"{self.operator} — {self.admin_client}"
