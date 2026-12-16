"""Tenant and TenantUser domain models."""

import uuid
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q

from apps.core.models import TenantScopedModel


class Tenant(models.Model):
    """Independent SaaS organization / clinic tenant."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    owner = models.ForeignKey(
        "accounts.User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="owned_tenants",
    )
    name = models.CharField(max_length=255)
    slug = models.SlugField(max_length=120, unique=True)
    business_category = models.CharField(max_length=64, default="clinic")
    requires_prepayment = models.BooleanField(default=False)
    prepayment_amount = models.DecimalField(
        max_digits=12, decimal_places=2, default=0
    )
    timezone = models.CharField(max_length=64, default="Asia/Tehran")
    locale = models.CharField(max_length=16, default="fa-IR")
    is_active = models.BooleanField(default=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "tenants"
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"{self.name} ({self.slug})"


class TenantUser(TenantScopedModel):
    """User belonging to a single isolated tenant."""

    class Role(models.TextChoices):
        ADMIN = "admin", "ادمین"
        MANAGER = "manager", "مدیر"
        STAFF = "staff", "کارشناس / اپراتور"
        VIEWER = "viewer", "مشاهده‌گر"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    full_name = models.CharField(max_length=255)
    phone = models.CharField(max_length=32, blank=True, default="")
    email = models.EmailField(blank=True, default="")
    role = models.CharField(
        max_length=20, choices=Role.choices, default=Role.STAFF, db_index=True
    )
    is_active = models.BooleanField(default=True, db_index=True)

    class Meta:
        db_table = "tenant_users"
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["tenant_id", "role"]),
            models.Index(fields=["tenant_id", "is_active"]),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["tenant_id", "email"],
                condition=~Q(email=""),
                name="uniq_tenant_user_email_per_tenant",
            ),
            models.UniqueConstraint(
                fields=["tenant_id", "phone"],
                condition=~Q(phone=""),
                name="uniq_tenant_user_phone_per_tenant",
            ),
        ]

    def clean(self):
        super().clean()
        if not self.phone and not self.email:
            raise ValidationError("حداقل یکی از فیلدهای شماره تماس یا ایمیل الزامی است.")

    def __str__(self) -> str:
        return f"{self.full_name} [{self.role}]"
