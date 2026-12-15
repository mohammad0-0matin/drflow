"""Core multi-tenant base models, TenantSnapshot, and ActivityLog."""

import uuid
from django.core.exceptions import ValidationError
from django.db import models

from apps.core.context import get_current_correlation_id, get_current_tenant_id


class TenantScopedQuerySet(models.QuerySet):
    """QuerySet providing explicit tenant isolation helper."""

    def for_tenant(self, tenant_id):
        return self.filter(tenant_id=tenant_id)


class TenantScopedManager(models.Manager):
    """Default manager that automatically scopes queries when tenant context is active."""

    def get_queryset(self):
        qs = TenantScopedQuerySet(self.model, using=self._db)
        current_tenant = get_current_tenant_id()
        if current_tenant is not None:
            return qs.filter(tenant_id=current_tenant)
        return qs

    def for_tenant(self, tenant_id):
        return TenantScopedQuerySet(self.model, using=self._db).filter(
            tenant_id=tenant_id
        )


class TenantScopedModel(models.Model):
    """Abstract base model enforcing tenant_id and timestamps on all domain models."""

    tenant_id = models.UUIDField(db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = TenantScopedManager()
    unscoped = models.Manager()

    class Meta:
        abstract = True

    def clean(self):
        super().clean()
        if self.tenant_id is None:
            ctx_tenant = get_current_tenant_id()
            if ctx_tenant is not None:
                self.tenant_id = ctx_tenant
        if self.tenant_id is None:
            raise ValidationError({"tenant_id": "شناسه مستأجر (tenant_id) الزامی است."})

    def save(self, *args, **kwargs):
        if self.tenant_id is None:
            ctx_tenant = get_current_tenant_id()
            if ctx_tenant is not None:
                self.tenant_id = ctx_tenant
        if self.tenant_id is None:
            raise ValidationError({"tenant_id": "شناسه مستأجر (tenant_id) الزامی است."})
        super().save(*args, **kwargs)


class TenantSnapshot(models.Model):
    """Local asynchronous projection of tenant & subscription state from RabbitMQ events."""

    class SubscriptionStatus(models.TextChoices):
        TRIAL = "trial", "آزمایشی"
        ACTIVE = "active", "فعال"
        SUSPENDED = "suspended", "تعلیق‌شده"
        EXPIRED = "expired", "منقضی‌شده"

    tenant_id = models.UUIDField(primary_key=True)
    tenant_name = models.CharField(max_length=255, blank=True, default="")
    slug = models.CharField(max_length=120, blank=True, default="")
    business_category = models.CharField(max_length=64, blank=True, default="clinic")
    requires_prepayment = models.BooleanField(default=False)
    prepayment_amount = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    is_active = models.BooleanField(default=True, db_index=True)
    subscription_status = models.CharField(
        max_length=32,
        choices=SubscriptionStatus.choices,
        default=SubscriptionStatus.ACTIVE,
        db_index=True,
    )
    plan_code = models.CharField(max_length=64, blank=True, default="")
    max_customers = models.PositiveIntegerField(default=500)
    monthly_notification_quota = models.PositiveIntegerField(default=1000)
    synced_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "tenant_snapshots"

    @property
    def can_run_retention(self) -> bool:
        return self.is_active and self.subscription_status in {
            self.SubscriptionStatus.ACTIVE,
            self.SubscriptionStatus.TRIAL,
        }

    def __str__(self) -> str:
        return f"TenantSnapshot<{self.tenant_id}> [{self.subscription_status}]"


class ActivityLog(TenantScopedModel):
    """Immutable audit/activity log scoped to a tenant."""

    class ActorType(models.TextChoices):
        USER = "user", "کاربر"
        ADMIN = "admin", "ادمین"
        SYSTEM = "system", "سیستم"
        GATEWAY = "gateway", "درگاه API"
        EVENT_CONSUMER = "event_consumer", "مصرف‌کننده رویداد"
        PATIENT = "patient", "بیمار / مراجع"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    actor_type = models.CharField(
        max_length=32, choices=ActorType.choices, default=ActorType.SYSTEM
    )
    actor_id = models.CharField(max_length=64, blank=True, default="")
    action = models.CharField(max_length=120, db_index=True)
    description = models.TextField(blank=True, default="")
    correlation_id = models.UUIDField(null=True, blank=True, db_index=True)
    event_id = models.UUIDField(null=True, blank=True, db_index=True)
    metadata_json = models.JSONField(default=dict, blank=True)

    class Meta:
        db_table = "activity_logs"
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["tenant_id", "-created_at"]),
            models.Index(fields=["tenant_id", "action"]),
        ]

    def __str__(self) -> str:
        return f"[{self.tenant_id}] {self.action}"


def record_activity(
    *,
    tenant_id,
    action: str,
    description: str = "",
    actor_type: str = ActivityLog.ActorType.SYSTEM,
    actor_id: str = "",
    correlation_id=None,
    event_id=None,
    metadata: dict | None = None,
) -> ActivityLog:
    """Create a tenant-scoped ActivityLog entry with correlation_id fallback."""
    resolved_correlation = correlation_id or get_current_correlation_id() or uuid.uuid4()
    return ActivityLog.unscoped.create(
        tenant_id=tenant_id,
        actor_type=actor_type,
        actor_id=str(actor_id) if actor_id else "",
        action=action,
        description=description,
        correlation_id=resolved_correlation,
        event_id=event_id,
        metadata_json=metadata or {},
    )
