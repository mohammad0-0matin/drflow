"""DRF permissions enforcing strict tenant_id presence and subscription gating."""

from rest_framework.permissions import BasePermission


class RequireValidTenant(BasePermission):
    """Rejects requests lacking a valid X-Tenant-ID header or belonging to an inactive tenant."""

    message = "هدر X-Tenant-ID معتبر برای دسترسی به این سرویس الزامی است."

    def has_permission(self, request, view) -> bool:
        tenant_id = getattr(request, "tenant_id", None)
        if tenant_id is None:
            self.message = "هدر X-Tenant-ID برای دسترسی به این منبع الزامی است."
            return False

        from apps.core.models import TenantSnapshot

        snapshot = TenantSnapshot.objects.filter(tenant_id=tenant_id).first()
        if snapshot is not None and not snapshot.is_active:
            self.message = "این سازمان غیرفعال شده است."
            return False

        return True


def is_subscription_operational(tenant_id) -> tuple[bool, str | None]:
    """Check local TenantSnapshot to enforce subscription active/suspended state."""
    from apps.core.models import TenantSnapshot

    snapshot = TenantSnapshot.objects.filter(tenant_id=tenant_id).first()
    if snapshot is None:
        return True, None
    if not snapshot.is_active:
        return False, "سازمان در وضعیت غیرفعال قرار دارد."
    if snapshot.subscription_status in {
        TenantSnapshot.SubscriptionStatus.SUSPENDED,
        TenantSnapshot.SubscriptionStatus.EXPIRED,
    }:
        return False, "اشتراک سازمان تعلیق یا منقضی شده است؛ اجرای عملیات جدید مجاز نیست."
    return True, None
