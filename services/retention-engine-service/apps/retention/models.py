"""Domain models for retention-engine-service: Patient, RetentionRule, FollowUpSchedule, ReturnConversion."""

import secrets
import uuid
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone

from apps.core.models import TenantScopedModel


def _generate_token_code() -> str:
    return secrets.token_urlsafe(9).replace("-", "").replace("_", "")[:12].upper()


class Patient(TenantScopedModel):
    """Patient / customer profile isolated per tenant_id."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    full_name = models.CharField(max_length=255)
    phone = models.CharField(max_length=32, db_index=True)
    email = models.EmailField(blank=True, default="")
    opted_out = models.BooleanField(default=False, db_index=True)
    external_ref = models.CharField(max_length=120, blank=True, default="", db_index=True)

    class Meta:
        db_table = "patients"
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["tenant_id", "opted_out"]),
            models.Index(fields=["tenant_id", "phone"]),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["tenant_id", "phone"],
                name="uniq_patient_phone_per_tenant",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.full_name} ({self.phone})"


class RetentionRule(TenantScopedModel):
    """Automated patient retention / recall rule scoped to a tenant."""

    class Category(models.TextChoices):
        CHECKUP = "checkup", "چکاپ دوره‌ای"
        BEAUTY = "beauty", "زیبایی"
        POST_VISIT = "post_visit", "پیگیری پس از مراجعه"
        SEASONAL = "seasonal", "فصلی"
        OTHER = "other", "سایر"

    class Channel(models.TextChoices):
        SMS = "sms", "پیامک"
        EMAIL = "email", "ایمیل"
        IN_APP = "in_app", "اعلان درون‌برنامه‌ای"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    title = models.CharField(max_length=255)
    category = models.CharField(
        max_length=64, default=Category.POST_VISIT, db_index=True
    )
    trigger_after_days = models.PositiveIntegerField(default=30)
    discount_code_prefix = models.CharField(max_length=32, blank=True, default="DRF")
    channel = models.CharField(
        max_length=16, choices=Channel.choices, default=Channel.SMS
    )
    template_code = models.CharField(max_length=80, default="visit_followup_30d")
    estimated_cost = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    is_active = models.BooleanField(default=True, db_index=True)

    class Meta:
        db_table = "retention_rules"
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["tenant_id", "is_active"]),
            models.Index(fields=["tenant_id", "category"]),
        ]

    def __str__(self) -> str:
        return f"{self.title} (+{self.trigger_after_days}d)"


class Service(TenantScopedModel):
    """Bookable clinical / business service offered by a tenant."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    title = models.CharField(max_length=255)
    duration_minutes = models.PositiveIntegerField(default=30)
    price = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    default_followup_days = models.PositiveIntegerField(default=30)
    is_active = models.BooleanField(default=True, db_index=True)

    class Meta:
        db_table = "services"
        ordering = ["title"]
        indexes = [
            models.Index(fields=["tenant_id", "is_active"]),
        ]

    def __str__(self) -> str:
        return f"{self.title} ({self.duration_minutes}m)"


class Appointment(TenantScopedModel):
    """Customer appointment booking scoped to a tenant."""

    class Status(models.TextChoices):
        BOOKED = "booked", "رزروشده"
        COMPLETED = "completed", "انجام‌شده"
        NO_SHOW = "no_show", "عدم حضور"
        CANCELLED = "cancelled", "لغوشده"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    patient_phone = models.CharField(max_length=32, db_index=True)
    patient_name = models.CharField(max_length=255)
    service = models.ForeignKey(
        Service, on_delete=models.PROTECT, related_name="appointments"
    )
    scheduled_at = models.DateTimeField(db_index=True)
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.BOOKED,
        db_index=True,
    )
    prepayment_paid = models.BooleanField(default=False)
    prepayment_amount = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    payment_ref = models.CharField(max_length=120, blank=True, default="")
    discount_code = models.CharField(max_length=64, blank=True, default="", db_index=True)
    notes = models.TextField(blank=True, default="")

    class Meta:
        db_table = "appointments"
        ordering = ["-scheduled_at"]
        indexes = [
            models.Index(fields=["tenant_id", "status", "scheduled_at"]),
            models.Index(fields=["patient_phone", "-scheduled_at"]),
        ]

    def clean(self):
        super().clean()
        if self.service_id and str(self.service.tenant_id) != str(self.tenant_id):
            raise ValidationError("سرویس انتخاب‌شده متعلق به این مستأجر نیست.")

    def __str__(self) -> str:
        return f"Appointment<{self.patient_phone}> {self.service.title} [{self.status}]"


class FollowUpSchedule(TenantScopedModel):
    """Scheduled follow-up / recall task with unique quick-access token_code."""

    class Status(models.TextChoices):
        PENDING = "pending", "در انتظار سررسید"
        QUEUED = "queued", "در صف ارسال"
        SENT = "sent", "ارسال‌شده"
        CONVERTED = "converted", "بازگشت موفق"
        CANCELLED = "cancelled", "لغوشده"
        PAUSED = "paused", "متوقف‌شده"
        DROPPED = "dropped", "رهاشده"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    patient = models.ForeignKey(
        Patient, on_delete=models.CASCADE, related_name="schedules"
    )
    rule = models.ForeignKey(
        RetentionRule, on_delete=models.PROTECT, related_name="schedules"
    )
    source_appointment = models.ForeignKey(
        Appointment,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="followup_schedules",
    )
    visit_date = models.DateTimeField(default=timezone.now)
    scheduled_for = models.DateTimeField(db_index=True)
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING,
        db_index=True,
    )
    is_no_show_recovery = models.BooleanField(default=False, db_index=True)
    expires_at = models.DateTimeField(null=True, blank=True, db_index=True)
    token_code = models.CharField(
        max_length=32, unique=True, db_index=True, default=_generate_token_code
    )
    discount_code = models.CharField(max_length=64, blank=True, default="")
    last_error = models.TextField(blank=True, default="")

    class Meta:
        db_table = "followup_schedules"
        ordering = ["scheduled_for", "-created_at"]
        indexes = [
            models.Index(fields=["tenant_id", "status", "scheduled_for"]),
            models.Index(fields=["tenant_id", "patient"]),
        ]

    def clean(self):
        super().clean()
        if self.patient_id and str(self.patient.tenant_id) != str(self.tenant_id):
            raise ValidationError("بیمار انتخاب‌شده متعلق به این مستأجر نیست.")
        if self.rule_id and str(self.rule.tenant_id) != str(self.tenant_id):
            raise ValidationError("قانون بازگشت انتخاب‌شده متعلق به این مستأجر نیست.")
        if (
            self.source_appointment_id
            and str(self.source_appointment.tenant_id) != str(self.tenant_id)
        ):
            raise ValidationError("نوبت مرتبط متعلق به این مستأجر نیست.")

    def save(self, *args, **kwargs):
        if not self.token_code:
            self.token_code = _generate_token_code()
        if not self.discount_code and self.rule_id:
            prefix = (self.rule.discount_code_prefix or "DRF").strip().upper()
            self.discount_code = f"{prefix}-{self.token_code[:6]}"
        super().save(*args, **kwargs)

    def __str__(self) -> str:
        return f"Schedule<{self.token_code}> [{self.status}]"


class ReturnConversion(TenantScopedModel):
    """Records a successful patient return conversion and financial ROI metrics."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    schedule = models.OneToOneField(
        FollowUpSchedule, on_delete=models.PROTECT, related_name="conversion"
    )
    patient = models.ForeignKey(
        Patient, on_delete=models.PROTECT, related_name="conversions"
    )
    converted_at = models.DateTimeField(default=timezone.now, db_index=True)
    revenue_amount = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    cost_amount = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    notes = models.TextField(blank=True, default="")

    class Meta:
        db_table = "return_conversions"
        ordering = ["-converted_at"]
        indexes = [
            models.Index(fields=["tenant_id", "-converted_at"]),
        ]

    def clean(self):
        super().clean()
        if self.schedule_id and str(self.schedule.tenant_id) != str(self.tenant_id):
            raise ValidationError("زمان‌بندی متعلق به این مستأجر نیست.")
        if self.patient_id and str(self.patient.tenant_id) != str(self.tenant_id):
            raise ValidationError("بیمار متعلق به این مستأجر نیست.")
        if (
            self.schedule_id
            and self.patient_id
            and self.schedule.patient_id != self.patient_id
        ):
            raise ValidationError("بیمار انتخاب‌شده با بیمار زمان‌بندی مطابقت ندارد.")

    def __str__(self) -> str:
        return f"Conversion<{self.schedule_id}> revenue={self.revenue_amount}"


class BroadcastCampaign(TenantScopedModel):
    """Broadcast SMS discount campaign targeting all active (non-opted-out) customers of a tenant."""

    class Status(models.TextChoices):
        DRAFT = "draft", "پیش‌نویس"
        SENT = "sent", "ارسال‌شده"
        COMPLETED = "completed", "تکمیل‌شده"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    title = models.CharField(max_length=255)
    discount_percent = models.PositiveIntegerField()
    discount_code = models.CharField(max_length=64, db_index=True)
    message_template = models.TextField()
    expires_at = models.DateTimeField(db_index=True)
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.SENT,
        db_index=True,
    )
    target_count = models.PositiveIntegerField(default=0)
    excluded_opted_out_count = models.PositiveIntegerField(default=0)
    sent_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "broadcast_campaigns"
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["tenant_id", "-created_at"]),
            models.Index(fields=["tenant_id", "discount_code"]),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["tenant_id", "discount_code"],
                name="uniq_campaign_discount_code_per_tenant",
            ),
        ]

    def save(self, *args, **kwargs):
        if not self.discount_code:
            suffix = secrets.token_hex(2).upper()
            self.discount_code = f"FLASH{self.discount_percent}{suffix}"
        else:
            self.discount_code = self.discount_code.strip().upper()
        super().save(*args, **kwargs)

    def __str__(self) -> str:
        return f"BroadcastCampaign<{self.tenant_id}> {self.title} ({self.discount_code})"
