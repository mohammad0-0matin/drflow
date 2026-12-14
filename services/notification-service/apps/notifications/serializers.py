"""DRF serializers for notification preferences, dispatches, delivery logs, and unsubscribe."""

from rest_framework import serializers

from apps.notifications.models import (
    DeliveryLog,
    MessageDispatch,
    NotificationPreference,
)


class DeliveryLogSerializer(serializers.ModelSerializer):
    class Meta:
        model = DeliveryLog
        fields = [
            "id",
            "tenant_id",
            "dispatch",
            "attempt_number",
            "provider",
            "status",
            "provider_message_id",
            "response_code",
            "detail",
            "created_at",
        ]
        read_only_fields = fields


class MessageDispatchSerializer(serializers.ModelSerializer):
    delivery_logs = DeliveryLogSerializer(many=True, read_only=True)

    class Meta:
        model = MessageDispatch
        fields = [
            "id",
            "tenant_id",
            "recall_task_id",
            "customer_id",
            "recipient_phone",
            "recipient_email",
            "channel",
            "template_code",
            "payload_json",
            "rendered_body",
            "status",
            "provider",
            "provider_message_id",
            "retry_count",
            "error_message",
            "sent_at",
            "created_at",
            "updated_at",
            "delivery_logs",
        ]
        read_only_fields = fields


class NotificationPreferenceSerializer(serializers.ModelSerializer):
    class Meta:
        model = NotificationPreference
        fields = [
            "id",
            "tenant_id",
            "recipient_phone",
            "recipient_email",
            "allow_sms",
            "allow_email",
            "allow_push",
            "opted_out",
            "monthly_limit",
            "unsubscribe_token",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "tenant_id", "unsubscribe_token", "created_at", "updated_at"]

    def validate(self, attrs):
        phone = attrs.get("recipient_phone", getattr(self.instance, "recipient_phone", ""))
        email = attrs.get("recipient_email", getattr(self.instance, "recipient_email", ""))
        if not (phone or "").strip() and not (email or "").strip():
            raise serializers.ValidationError(
                "حداقل یکی از فیلدهای شماره تماس یا ایمیل مخاطب الزامی است."
            )
        return attrs


class PublicUnsubscribeSerializer(serializers.Serializer):
    token = serializers.CharField(max_length=32, required=False, allow_blank=True)
    tenant_id = serializers.UUIDField(required=False, allow_null=True)
    recipient_phone = serializers.CharField(
        max_length=32, required=False, allow_blank=True, default=""
    )
    recipient_email = serializers.EmailField(required=False, allow_blank=True, default="")
    customer_id = serializers.UUIDField(required=False, allow_null=True)
