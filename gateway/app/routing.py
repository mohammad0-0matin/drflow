"""Route resolution table mapping API Gateway paths to DrFlow microservices."""

from dataclasses import dataclass

from app.config import settings


@dataclass(frozen=True)
class RouteMatch:
    service_name: str
    base_url: str
    upstream_path: str
    require_tenant: bool
    require_auth: bool = False
    require_platform_admin: bool = False


def resolve_route(
    path: str,
    service_hint: str | None = None,
    method: str = "GET",
) -> RouteMatch | None:
    """
    Match an incoming gateway URL path to one of the 3 backend microservices
    and specify two-tier access requirements:
    1) is_platform_admin == True (platform-wide admin routes)
    2) any authenticated user (own booking, POST /api/tenants/, /api/tenants/my/, and own clinic routes)
    """
    normalized = "/" + path.lstrip("/")
    http_method = (method or "GET").upper()

    # Auth & Payment routes (tenant-subscription-service)
    if (
        normalized.startswith("/api/auth/otp/")
        or normalized.startswith("/api/auth/login")
    ):
        return RouteMatch(
            service_name="tenant-subscription-service",
            base_url=settings.TENANT_SERVICE_URL,
            upstream_path=normalized,
            require_tenant=False,
            require_auth=False,
            require_platform_admin=False,
        )
    if (
        normalized.startswith("/api/auth/me")
        or normalized.startswith("/api/auth/set-password")
        or normalized.startswith("/api/payments/simulate")
    ):
        return RouteMatch(
            service_name="tenant-subscription-service",
            base_url=settings.TENANT_SERVICE_URL,
            upstream_path=normalized,
            require_tenant=False,
            require_auth=True,
            require_platform_admin=False,
        )

    # Explicit service-prefixed pass-throughs (scoped to user's own tenant_id)
    if normalized.startswith("/api/tenant-service/"):
        return RouteMatch(
            service_name="tenant-subscription-service",
            base_url=settings.TENANT_SERVICE_URL,
            upstream_path="/api/" + normalized[len("/api/tenant-service/"):],
            require_tenant=True,
            require_auth=True,
            require_platform_admin=False,
        )
    if normalized.startswith("/api/retention-service/"):
        return RouteMatch(
            service_name="retention-engine-service",
            base_url=settings.RETENTION_SERVICE_URL,
            upstream_path="/api/" + normalized[len("/api/retention-service/"):],
            require_tenant=True,
            require_auth=True,
            require_platform_admin=False,
        )
    if normalized.startswith("/api/notification-service/"):
        return RouteMatch(
            service_name="notification-service",
            base_url=settings.NOTIFICATION_SERVICE_URL,
            upstream_path="/api/" + normalized[len("/api/notification-service/"):],
            require_tenant=True,
            require_auth=True,
            require_platform_admin=False,
        )

    # Self-service clinic lookup/update (/api/tenants/my/) for any authenticated user
    if normalized.startswith("/api/tenants/my"):
        return RouteMatch(
            service_name="tenant-subscription-service",
            base_url=settings.TENANT_SERVICE_URL,
            upstream_path=normalized,
            require_tenant=False,
            require_auth=True,
            require_platform_admin=False,
        )

    # Tenant & Subscription Service routes:
    # POST /api/tenants/ open to any logged-in user; GET /api/tenants/ (and edits) platform_admin only
    if normalized.startswith("/api/tenants"):
        return RouteMatch(
            service_name="tenant-subscription-service",
            base_url=settings.TENANT_SERVICE_URL,
            upstream_path=normalized,
            require_tenant=False,
            require_auth=True,
            require_platform_admin=(http_method != "POST"),
        )
    if normalized.startswith("/api/plans"):
        is_write = http_method not in {"GET", "HEAD", "OPTIONS"}
        return RouteMatch(
            service_name="tenant-subscription-service",
            base_url=settings.TENANT_SERVICE_URL,
            upstream_path=normalized,
            require_tenant=False,
            require_auth=True,
            require_platform_admin=is_write,
        )
    if normalized.startswith("/api/users") or normalized.startswith("/api/subscriptions"):
        return RouteMatch(
            service_name="tenant-subscription-service",
            base_url=settings.TENANT_SERVICE_URL,
            upstream_path=normalized,
            require_tenant=True,
            require_auth=True,
            require_platform_admin=False,
        )

    # Retention Engine Service routes
    if normalized.startswith("/api/public/followups") or normalized.startswith(
        "/api/public/tenants"
    ):
        return RouteMatch(
            service_name="retention-engine-service",
            base_url=settings.RETENTION_SERVICE_URL,
            upstream_path=normalized,
            require_tenant=False,
            require_auth=False,
            require_platform_admin=False,
        )
    if normalized.startswith("/api/appointments/book") or normalized.startswith(
        "/api/appointments/my"
    ):
        return RouteMatch(
            service_name="retention-engine-service",
            base_url=settings.RETENTION_SERVICE_URL,
            upstream_path=normalized,
            require_tenant=False,
            require_auth=True,
            require_platform_admin=False,
        )
    if (
        normalized.startswith("/api/patients")
        or normalized.startswith("/api/retention-rules")
        or normalized.startswith("/api/schedules")
        or normalized.startswith("/api/visits")
        or normalized.startswith("/api/analytics")
        or normalized.startswith("/api/services")
        or normalized.startswith("/api/appointments")
        or normalized.startswith("/api/campaigns")
    ):
        return RouteMatch(
            service_name="retention-engine-service",
            base_url=settings.RETENTION_SERVICE_URL,
            upstream_path=normalized,
            require_tenant=True,
            require_auth=True,
            require_platform_admin=False,
        )

    # Notification Service routes
    if normalized.startswith("/api/public/unsubscribe"):
        return RouteMatch(
            service_name="notification-service",
            base_url=settings.NOTIFICATION_SERVICE_URL,
            upstream_path=normalized,
            require_tenant=False,
            require_auth=False,
            require_platform_admin=False,
        )
    if normalized.startswith("/api/dispatches") or normalized.startswith("/api/preferences"):
        return RouteMatch(
            service_name="notification-service",
            base_url=settings.NOTIFICATION_SERVICE_URL,
            upstream_path=normalized,
            require_tenant=True,
            require_auth=True,
            require_platform_admin=False,
        )

    # Shared /api/activity-logs route disambiguated by optional ?service= hint
    if normalized.startswith("/api/activity-logs"):
        hint_map = {
            "tenant": ("tenant-subscription-service", settings.TENANT_SERVICE_URL),
            "tenant-subscription-service": (
                "tenant-subscription-service",
                settings.TENANT_SERVICE_URL,
            ),
            "retention": ("retention-engine-service", settings.RETENTION_SERVICE_URL),
            "retention-engine-service": (
                "retention-engine-service",
                settings.RETENTION_SERVICE_URL,
            ),
            "notification": ("notification-service", settings.NOTIFICATION_SERVICE_URL),
            "notification-service": (
                "notification-service",
                settings.NOTIFICATION_SERVICE_URL,
            ),
        }
        svc_name, svc_url = hint_map.get(
            (service_hint or "").strip().lower(),
            ("tenant-subscription-service", settings.TENANT_SERVICE_URL),
        )
        return RouteMatch(
            service_name=svc_name,
            base_url=svc_url,
            upstream_path=normalized,
            require_tenant=True,
            require_auth=True,
            require_platform_admin=False,
        )

    return None
