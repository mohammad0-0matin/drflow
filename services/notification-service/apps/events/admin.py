from django.contrib import admin
from apps.events.models import ProcessedEvent


@admin.register(ProcessedEvent)
class ProcessedEventAdmin(admin.ModelAdmin):
    list_display = ("event_id", "event_name", "tenant_id", "processed_at")
    list_filter = ("event_name",)
    search_fields = ("event_id", "tenant_id", "event_name")
    readonly_fields = (
        "event_id",
        "event_name",
        "tenant_id",
        "correlation_id",
        "processed_at",
    )
