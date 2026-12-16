"""SubscriptionPlan and Subscription domain models."""

from datetime import timedelta
import uuid
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone

from apps.core.models import TenantScopedModel


class SubscriptionPlan(models.Model):
    """SaaS subscription plan catalog."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=120)
    code = models.SlugField(max_length=64, unique=True)
    monthly_price = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    message_quota = models.PositiveIntegerField(default=1000)
    max_users = models.PositiveIntegerField(default=5)
    max_customers = models.PositiveIntegerField(default=500)
    features_json = models.JSONField(default=dict, blank=True)
    is_active = models.BooleanField(default=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "subscription_plans"
        ordering = ["monthly_price", "name"]

    def __str__(self) -> str:
        return f"{self.name} ({self.code})"


class Subscription(TenantScopedModel):
    """Tenant-scoped subscription linking a tenant_id to a SubscriptionPlan."""

    class Status(models.TextChoices):
        TRIAL = "trial", "آزمایشی"
        ACTIVE = "active", "فعال"
        SUSPENDED = "suspended", "تعلیق‌شده"
        EXPIRED = "expired", "منقضی‌شده"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    plan = models.ForeignKey(
        SubscriptionPlan,
        on_delete=models.PROTECT,
        related_name="subscriptions",
    )
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.TRIAL,
        db_index=True,
    )
    starts_at = models.DateTimeField(default=timezone.now)
    ends_at = models.DateTimeField()
    used_quota = models.PositiveIntegerField(default=0)
    extra_quota = models.PositiveIntegerField(default=0)

    class Meta:
        db_table = "subscriptions"
        ordering = ["-starts_at"]
        indexes = [
            models.Index(fields=["tenant_id", "status"]),
            models.Index(fields=["tenant_id", "-starts_at"]),
        ]

    def clean(self):
        super().clean()
        if self.starts_at and self.ends_at and self.ends_at <= self.starts_at:
            raise ValidationError({"ends_at": "تاریخ پایان اشتراک باید بعد از تاریخ شروع باشد."})

    @property
    def total_quota(self) -> int:
        return self.plan.message_quota + self.extra_quota

    @property
    def remaining_quota(self) -> int:
        return max(0, self.total_quota - self.used_quota)

    @property
    def is_currently_active(self) -> bool:
        now = timezone.now()
        return (
            self.status in {self.Status.ACTIVE, self.Status.TRIAL}
            and self.starts_at <= now <= self.ends_at
        )

    def activate(self, duration_days: int | None = None) -> None:
        now = timezone.now()
        self.status = self.Status.ACTIVE
        if duration_days is not None:
            self.starts_at = now
            self.ends_at = now + timedelta(days=duration_days)
        elif self.ends_at <= now:
            self.starts_at = now
            self.ends_at = now + timedelta(days=30)
        self.save()

    def renew_or_upgrade(self, new_plan: SubscriptionPlan, duration_days: int = 30) -> None:
        """Accumulate remaining SMS quota and extend ends_at when renewing an active subscription."""
        now = timezone.now()
        if self.is_currently_active:
            current_remaining = self.remaining_quota
            self.plan = new_plan
            self.extra_quota = current_remaining + self.used_quota
            base_end = self.ends_at if self.ends_at > now else now
            self.ends_at = base_end + timedelta(days=duration_days)
            self.status = self.Status.ACTIVE
        else:
            self.plan = new_plan
            self.extra_quota = 0
            self.used_quota = 0
            self.starts_at = now
            self.ends_at = now + timedelta(days=duration_days)
            self.status = self.Status.ACTIVE
        self.save()

    def suspend(self) -> None:
        self.status = self.Status.SUSPENDED
        self.save(update_fields=["status", "updated_at"])

    def __str__(self) -> str:
        return f"Subscription<{self.tenant_id}> {self.plan.code} [{self.status}]"


def _generate_gateway_ref() -> str:
    return f"SIM-{uuid.uuid4().hex[:12].upper()}"


class PaymentTransaction(TenantScopedModel):
    """Simulated payment transaction for subscriptions or appointment prepayments."""

    class TransactionType(models.TextChoices):
        SUBSCRIPTION = "subscription", "خرید یا تمدید اشتراک"
        APPOINTMENT_PREPAYMENT = "appointment_prepayment", "پیش‌پرداخت نوبت"

    class Status(models.TextChoices):
        PENDING = "pending", "در انتظار"
        SUCCESS = "success", "موفق"
        FAILED = "failed", "ناموفق"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    transaction_type = models.CharField(
        max_length=32,
        choices=TransactionType.choices,
        default=TransactionType.SUBSCRIPTION,
        db_index=True,
    )
    subscription = models.ForeignKey(
        Subscription,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="payments",
    )
    reference_id = models.CharField(max_length=64, blank=True, default="")
    amount = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING,
        db_index=True,
    )
    gateway_ref = models.CharField(
        max_length=64, unique=True, default=_generate_gateway_ref
    )
    metadata_json = models.JSONField(default=dict, blank=True)

    class Meta:
        db_table = "payment_transactions"
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["tenant_id", "transaction_type", "status"]),
        ]

    def __str__(self) -> str:
        return f"Payment<{self.gateway_ref}> {self.transaction_type} [{self.status}]"
