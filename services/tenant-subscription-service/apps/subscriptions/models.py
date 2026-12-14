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
    def remaining_quota(self) -> int:
        return max(0, self.plan.message_quota - self.used_quota)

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

    def suspend(self) -> None:
        self.status = self.Status.SUSPENDED
        self.save(update_fields=["status", "updated_at"])

    def __str__(self) -> str:
        return f"Subscription<{self.tenant_id}> {self.plan.code} [{self.status}]"
