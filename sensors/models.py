from django.db import models

class Dht11(models.Model):
    # Match the JSON keys sent by the ESP8266.
    temperature = models.FloatField()
    humidity = models.FloatField()
    # Django supplies the timestamp when the row is created.
    date = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.temperature} °C / {self.humidity} %"
