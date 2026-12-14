from django.contrib import admin
from apps.core.models import ActivityLog


@admin.register(ActivityLog)
class ActivityLogAdmin(admin.ModelAdmin):
    list_display = ("action", "tenant_id", "actor_type", "correlation_id", "created_at")
    list_filter = ("actor_type", "action")
    search_fields = ("tenant_id", "action", "description", "correlation_id")
    readonly_fields = (
        "id",
        "tenant_id",
        "actor_type",
        "actor_id",
        "action",
        "description",
        "correlation_id",
        "event_id",
        "metadata_json",
        "created_at",
        "updated_at",
    )

    def get_queryset(self, request):
        return ActivityLog.unscoped.all()
