from django.contrib import admin
from .models import AccuseReception, Dht11, OperatorAssignment

@admin.register(Dht11)
class Dht11Admin(admin.ModelAdmin):
    list_display = ("id", "temperature", "humidity", "date")
    ordering = ("-date",)


@admin.register(AccuseReception)
class AccuseReceptionAdmin(admin.ModelAdmin):
    list_display = ("id", "operator", "title", "created_at")
    search_fields = ("operator__email", "title", "message")
    readonly_fields = ("operator", "title", "message", "created_at")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(OperatorAssignment)
class OperatorAssignmentAdmin(admin.ModelAdmin):
    list_display = ("operator", "admin_client")
    search_fields = ("operator__email", "admin_client__email")
    readonly_fields = ("operator", "admin_client")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
