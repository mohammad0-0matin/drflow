from django.contrib import admin
from apps.notifications.models import (
    DeliveryLog,
    MessageDispatch,
    NotificationPreference,
)


@admin.register(NotificationPreference)
class NotificationPreferenceAdmin(admin.ModelAdmin):
    list_display = (
        "tenant_id",
        "recipient_phone",
        "recipient_email",
        "opted_out",
        "allow_sms",
        "allow_email",
        "monthly_limit",
    )
    list_filter = ("opted_out", "allow_sms", "allow_email", "allow_push")
    search_fields = ("tenant_id", "recipient_phone", "recipient_email", "unsubscribe_token")

    def get_queryset(self, request):
        return NotificationPreference.unscoped.all()


@admin.register(MessageDispatch)
class MessageDispatchAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "tenant_id",
        "channel",
        "recipient_phone",
        "status",
        "retry_count",
        "sent_at",
    )
    list_filter = ("status", "channel")
    search_fields = ("tenant_id", "recall_task_id", "recipient_phone", "recipient_email")

    def get_queryset(self, request):
        return MessageDispatch.unscoped.all()


@admin.register(DeliveryLog)
class DeliveryLogAdmin(admin.ModelAdmin):
    list_display = ("dispatch", "tenant_id", "attempt_number", "status", "response_code", "created_at")
    list_filter = ("status",)
    search_fields = ("tenant_id", "provider_message_id", "response_code")

    def get_queryset(self, request):
        return DeliveryLog.unscoped.all()
