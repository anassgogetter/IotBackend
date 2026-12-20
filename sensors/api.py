from rest_framework import generics
from rest_framework.decorators import api_view
from rest_framework.response import Response
from .models import Dht11
from .serializers import DHT11Serializer

@api_view(["GET"])
def list_measurements(request):
    rows = Dht11.objects.order_by("-date")
    return Response({"data": DHT11Serializer(rows, many=True).data})

class CreateMeasurement(generics.CreateAPIView):
    queryset = Dht11.objects.all()
    serializer_class = DHT11Serializer
