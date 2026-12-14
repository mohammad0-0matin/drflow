"""Domain models for notification-service: NotificationPreference, MessageDispatch, DeliveryLog."""

import secrets
import uuid
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q

from apps.core.models import TenantScopedModel


def _generate_unsubscribe_token() -> str:
    return secrets.token_urlsafe(12).replace("-", "").replace("_", "")[:16].upper()


class NotificationPreference(TenantScopedModel):
    """Per-tenant recipient channel preferences and opt-out state."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    recipient_phone = models.CharField(max_length=32, blank=True, default="", db_index=True)
    recipient_email = models.EmailField(blank=True, default="", db_index=True)
    allow_sms = models.BooleanField(default=True)
    allow_email = models.BooleanField(default=True)
    allow_push = models.BooleanField(default=True)
    opted_out = models.BooleanField(default=False, db_index=True)
    monthly_limit = models.PositiveIntegerField(default=30)
    unsubscribe_token = models.CharField(
        max_length=32,
        unique=True,
        db_index=True,
        default=_generate_unsubscribe_token,
    )

    class Meta:
        db_table = "notification_preferences"
        ordering = ["-updated_at"]
        indexes = [
            models.Index(fields=["tenant_id", "opted_out"]),
            models.Index(fields=["tenant_id", "recipient_phone"]),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["tenant_id", "recipient_phone"],
                condition=~Q(recipient_phone=""),
                name="uniq_notif_pref_phone_per_tenant",
            ),
            models.UniqueConstraint(
                fields=["tenant_id", "recipient_email"],
                condition=~Q(recipient_email=""),
                name="uniq_notif_pref_email_per_tenant",
            ),
        ]

    def clean(self):
        super().clean()
        if not (self.recipient_phone or "").strip() and not (self.recipient_email or "").strip():
            raise ValidationError(
                "حداقل یکی از فیلدهای شماره تماس یا ایمیل مخاطب الزامی است."
            )

    def allows_channel(self, channel: str) -> bool:
        if self.opted_out:
            return False
        mapping = {
            "sms": self.allow_sms,
            "email": self.allow_email,
            "push": self.allow_push,
            "in_app": True,
        }
        return mapping.get(channel, True)

    def __str__(self) -> str:
        contact = self.recipient_phone or self.recipient_email
        return f"Preference<{self.tenant_id}> {contact} opted_out={self.opted_out}"


class MessageDispatch(TenantScopedModel):
    """Represents a notification dispatch record isolated per tenant_id."""

    class Channel(models.TextChoices):
        SMS = "sms", "پیامک"
        EMAIL = "email", "ایمیل"
        PUSH = "push", "اعلان پوش"
        IN_APP = "in_app", "درون‌برنامه‌ای"

    class Status(models.TextChoices):
        QUEUED = "queued", "در صف"
        SENT = "sent", "ارسال‌شده"
        DELIVERED = "delivered", "تحویل‌شده"
        FAILED = "failed", "ناموفق"
        BLOCKED = "blocked", "مسدودشده"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    recall_task_id = models.UUIDField(null=True, blank=True, db_index=True)
    customer_id = models.UUIDField(null=True, blank=True, db_index=True)
    recipient_phone = models.CharField(max_length=32, blank=True, default="", db_index=True)
    recipient_email = models.EmailField(blank=True, default="")
    channel = models.CharField(
        max_length=16, choices=Channel.choices, default=Channel.SMS, db_index=True
    )
    template_code = models.CharField(
        max_length=80, blank=True, default="visit_followup_30d"
    )
    payload_json = models.JSONField(default=dict, blank=True)
    rendered_body = models.TextField(blank=True, default="")
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.QUEUED,
        db_index=True,
    )
    provider = models.CharField(max_length=64, blank=True, default="")
    provider_message_id = models.CharField(max_length=120, blank=True, default="")
    retry_count = models.PositiveIntegerField(default=0)
    error_message = models.TextField(blank=True, default="")
    sent_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "message_dispatches"
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["tenant_id", "status", "-created_at"]),
            models.Index(fields=["tenant_id", "recall_task_id"]),
        ]

    def __str__(self) -> str:
        return f"Dispatch<{self.id}> {self.channel} [{self.status}]"


class DeliveryLog(TenantScopedModel):
    """Per-attempt provider delivery audit trail linked to a MessageDispatch."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    dispatch = models.ForeignKey(
        MessageDispatch, on_delete=models.CASCADE, related_name="delivery_logs"
    )
    attempt_number = models.PositiveIntegerField(default=1)
    provider = models.CharField(max_length=64, blank=True, default="")
    status = models.CharField(max_length=20, choices=MessageDispatch.Status.choices)
    provider_message_id = models.CharField(max_length=120, blank=True, default="")
    response_code = models.CharField(max_length=64, blank=True, default="")
    detail = models.TextField(blank=True, default="")

    class Meta:
        db_table = "delivery_logs"
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["tenant_id", "dispatch"]),
        ]

    def clean(self):
        super().clean()
        if self.dispatch_id and str(self.dispatch.tenant_id) != str(self.tenant_id):
            raise ValidationError("ارسال انتخاب‌شده متعلق به این مستأجر نیست.")

    def __str__(self) -> str:
        return f"DeliveryLog<{self.dispatch_id}> #{self.attempt_number} [{self.status}]"
