"""Route resolution table mapping API Gateway paths to DrFlow microservices."""

from dataclasses import dataclass

from app.config import settings


@dataclass(frozen=True)
class RouteMatch:
    service_name: str
    base_url: str
    upstream_path: str
    require_tenant: bool


def resolve_route(path: str, service_hint: str | None = None) -> RouteMatch | None:
    """
    Match an incoming gateway URL path to one of the 3 backend microservices.
    Returns RouteMatch or None if no route matches.
    """
    normalized = "/" + path.lstrip("/")

    # Explicit service-prefixed activity logs or pass-throughs
    if normalized.startswith("/api/tenant-service/"):
        return RouteMatch(
            service_name="tenant-subscription-service",
            base_url=settings.TENANT_SERVICE_URL,
            upstream_path="/api/" + normalized[len("/api/tenant-service/"):],
            require_tenant=True,
        )
    if normalized.startswith("/api/retention-service/"):
        return RouteMatch(
            service_name="retention-engine-service",
            base_url=settings.RETENTION_SERVICE_URL,
            upstream_path="/api/" + normalized[len("/api/retention-service/"):],
            require_tenant=True,
        )
    if normalized.startswith("/api/notification-service/"):
        return RouteMatch(
            service_name="notification-service",
            base_url=settings.NOTIFICATION_SERVICE_URL,
            upstream_path="/api/" + normalized[len("/api/notification-service/"):],
            require_tenant=True,
        )

    # Tenant & Subscription Service routes
    if normalized.startswith("/api/tenants"):
        return RouteMatch(
            service_name="tenant-subscription-service",
            base_url=settings.TENANT_SERVICE_URL,
            upstream_path=normalized,
            require_tenant=False,
        )
    if normalized.startswith("/api/plans"):
        return RouteMatch(
            service_name="tenant-subscription-service",
            base_url=settings.TENANT_SERVICE_URL,
            upstream_path=normalized,
            require_tenant=False,
        )
    if normalized.startswith("/api/users") or normalized.startswith("/api/subscriptions"):
        return RouteMatch(
            service_name="tenant-subscription-service",
            base_url=settings.TENANT_SERVICE_URL,
            upstream_path=normalized,
            require_tenant=True,
        )

    # Retention Engine Service routes
    if normalized.startswith("/api/public/followups"):
        return RouteMatch(
            service_name="retention-engine-service",
            base_url=settings.RETENTION_SERVICE_URL,
            upstream_path=normalized,
            require_tenant=False,
        )
    if (
        normalized.startswith("/api/patients")
        or normalized.startswith("/api/retention-rules")
        or normalized.startswith("/api/schedules")
        or normalized.startswith("/api/visits")
        or normalized.startswith("/api/analytics")
    ):
        return RouteMatch(
            service_name="retention-engine-service",
            base_url=settings.RETENTION_SERVICE_URL,
            upstream_path=normalized,
            require_tenant=True,
        )

    # Notification Service routes
    if normalized.startswith("/api/public/unsubscribe"):
        return RouteMatch(
            service_name="notification-service",
            base_url=settings.NOTIFICATION_SERVICE_URL,
            upstream_path=normalized,
            require_tenant=False,
        )
    if normalized.startswith("/api/dispatches") or normalized.startswith("/api/preferences"):
        return RouteMatch(
            service_name="notification-service",
            base_url=settings.NOTIFICATION_SERVICE_URL,
            upstream_path=normalized,
            require_tenant=True,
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
        )

    return None
