"""Route resolution table mapping API Gateway paths to DrFlow microservices."""

from dataclasses import dataclass

from app.config import settings


PLATFORM_ADMIN_ROLES: frozenset[str] = frozenset({"platform_admin"})
TENANT_PANEL_ROLES: frozenset[str] = frozenset({"platform_admin", "tenant_owner"})
ALL_AUTHENTICATED_ROLES: frozenset[str] = frozenset(
    {"platform_admin", "tenant_owner", "customer"}
)


@dataclass(frozen=True)
class RouteMatch:
    service_name: str
    base_url: str
    upstream_path: str
    require_tenant: bool
    require_auth: bool = False
    allowed_roles: frozenset[str] | None = None


def resolve_route(
    path: str,
    service_hint: str | None = None,
    method: str = "GET",
) -> RouteMatch | None:
    """
    Match an incoming gateway URL path to one of the 3 backend microservices
    and specify tenant/RBAC requirements.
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
            allowed_roles=None,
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
            allowed_roles=ALL_AUTHENTICATED_ROLES,
        )

    # Explicit service-prefixed pass-throughs (Tenant panel / Platform admin)
    if normalized.startswith("/api/tenant-service/"):
        return RouteMatch(
            service_name="tenant-subscription-service",
            base_url=settings.TENANT_SERVICE_URL,
            upstream_path="/api/" + normalized[len("/api/tenant-service/"):],
            require_tenant=True,
            require_auth=True,
            allowed_roles=TENANT_PANEL_ROLES,
        )
    if normalized.startswith("/api/retention-service/"):
        return RouteMatch(
            service_name="retention-engine-service",
            base_url=settings.RETENTION_SERVICE_URL,
            upstream_path="/api/" + normalized[len("/api/retention-service/"):],
            require_tenant=True,
            require_auth=True,
            allowed_roles=TENANT_PANEL_ROLES,
        )
    if normalized.startswith("/api/notification-service/"):
        return RouteMatch(
            service_name="notification-service",
            base_url=settings.NOTIFICATION_SERVICE_URL,
            upstream_path="/api/" + normalized[len("/api/notification-service/"):],
            require_tenant=True,
            require_auth=True,
            allowed_roles=TENANT_PANEL_ROLES,
        )

    # Tenant & Subscription Service routes
    if normalized.startswith("/api/tenants"):
        return RouteMatch(
            service_name="tenant-subscription-service",
            base_url=settings.TENANT_SERVICE_URL,
            upstream_path=normalized,
            require_tenant=False,
            require_auth=True,
            allowed_roles=PLATFORM_ADMIN_ROLES,
        )
    if normalized.startswith("/api/plans"):
        allowed = (
            TENANT_PANEL_ROLES
            if http_method in {"GET", "HEAD", "OPTIONS"}
            else PLATFORM_ADMIN_ROLES
        )
        return RouteMatch(
            service_name="tenant-subscription-service",
            base_url=settings.TENANT_SERVICE_URL,
            upstream_path=normalized,
            require_tenant=False,
            require_auth=True,
            allowed_roles=allowed,
        )
    if normalized.startswith("/api/users") or normalized.startswith("/api/subscriptions"):
        return RouteMatch(
            service_name="tenant-subscription-service",
            base_url=settings.TENANT_SERVICE_URL,
            upstream_path=normalized,
            require_tenant=True,
            require_auth=True,
            allowed_roles=TENANT_PANEL_ROLES,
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
            allowed_roles=None,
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
            allowed_roles=ALL_AUTHENTICATED_ROLES,
        )
    if (
        normalized.startswith("/api/patients")
        or normalized.startswith("/api/retention-rules")
        or normalized.startswith("/api/schedules")
        or normalized.startswith("/api/visits")
        or normalized.startswith("/api/analytics")
        or normalized.startswith("/api/services")
        or normalized.startswith("/api/appointments")
    ):
        return RouteMatch(
            service_name="retention-engine-service",
            base_url=settings.RETENTION_SERVICE_URL,
            upstream_path=normalized,
            require_tenant=True,
            require_auth=True,
            allowed_roles=TENANT_PANEL_ROLES,
        )

    # Notification Service routes
    if normalized.startswith("/api/public/unsubscribe"):
        return RouteMatch(
            service_name="notification-service",
            base_url=settings.NOTIFICATION_SERVICE_URL,
            upstream_path=normalized,
            require_tenant=False,
            require_auth=False,
            allowed_roles=None,
        )
    if normalized.startswith("/api/dispatches") or normalized.startswith("/api/preferences"):
        return RouteMatch(
            service_name="notification-service",
            base_url=settings.NOTIFICATION_SERVICE_URL,
            upstream_path=normalized,
            require_tenant=True,
            require_auth=True,
            allowed_roles=TENANT_PANEL_ROLES,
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
            allowed_roles=TENANT_PANEL_ROLES,
        )

    return None
