"""User and OTPCode models for dual phone-OTP and password authentication."""

from datetime import timedelta
import secrets
import uuid
from django.contrib.auth.hashers import check_password, make_password
from django.db import models
from django.utils import timezone

from apps.tenants.models import Tenant


def generate_six_digit_otp() -> str:
    return f"{secrets.randbelow(900000) + 100000}"


class User(models.Model):
    """Platform-wide user account supporting phone+OTP and optional password login."""

    class Role(models.TextChoices):
        PLATFORM_ADMIN = "platform_admin", "ادمین کل پلتفرم"
        TENANT_OWNER = "tenant_owner", "مالک / مدیر سازمان"
        CUSTOMER = "customer", "مشتری / مراجع"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    phone = models.CharField(max_length=32, unique=True, db_index=True)
    full_name = models.CharField(max_length=255, blank=True, default="")
    password = models.CharField(max_length=255, blank=True, default="")
    role = models.CharField(
        max_length=32,
        choices=Role.choices,
        default=Role.CUSTOMER,
        db_index=True,
    )
    tenant = models.ForeignKey(
        Tenant,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="accounts",
    )
    is_active = models.BooleanField(default=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "drflow_users"
        ordering = ["-created_at"]

    def set_password(self, raw_password: str) -> None:
        self.password = make_password(raw_password)

    def check_password(self, raw_password: str) -> bool:
        if not self.password:
            return False
        return check_password(raw_password, self.password)

    @property
    def has_password(self) -> bool:
        return bool(self.password)

    def __str__(self) -> str:
        return f"{self.phone} [{self.role}]"


class OTPCode(models.Model):
    """Short-lived 6-digit OTP code for phone verification (5-minute TTL)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    phone = models.CharField(max_length=32, db_index=True)
    code = models.CharField(max_length=6)
    expires_at = models.DateTimeField(db_index=True)
    is_used = models.BooleanField(default=False, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "otp_codes"
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["phone", "code", "is_used"]),
        ]

    @classmethod
    def issue_for_phone(cls, phone: str, ttl_minutes: int = 5) -> "OTPCode":
        cls.objects.filter(phone=phone, is_used=False).update(is_used=True)
        return cls.objects.create(
            phone=phone,
            code=generate_six_digit_otp(),
            expires_at=timezone.now() + timedelta(minutes=ttl_minutes),
        )

    @property
    def is_valid(self) -> bool:
        return not self.is_used and self.expires_at > timezone.now()

    def __str__(self) -> str:
        return f"OTP<{self.phone}> used={self.is_used}"
