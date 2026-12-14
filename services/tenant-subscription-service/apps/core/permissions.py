"""DRF permissions enforcing strict tenant_id presence and tenant existence."""

from rest_framework.permissions import BasePermission


class RequireValidTenant(BasePermission):
    """Rejects requests lacking a valid active X-Tenant-ID header."""

    message = "هدر X-Tenant-ID معتبر و فعال برای دسترسی به این سرویس الزامی است."

    def has_permission(self, request, view) -> bool:
        tenant_id = getattr(request, "tenant_id", None)
        if tenant_id is None:
            self.message = "هدر X-Tenant-ID برای دسترسی به این منبع الزامی است."
            return False

        from apps.tenants.models import Tenant

        if not Tenant.objects.filter(id=tenant_id, is_active=True).exists():
            self.message = "مستأجر مشخص‌شده یافت نشد یا غیرفعال است."
            return False

        return True
