"""Standard DrFlow event envelope builder and payload validators."""

from datetime import datetime, timezone
import uuid
from django.conf import settings

from apps.core.context import get_current_correlation_id

EVENT_VERSION = "1.0"

TENANT_CREATED = "tenant.created"
TENANT_UPDATED = "tenant.updated"
SUBSCRIPTION_ACTIVATED = "subscription.activated"
SUBSCRIPTION_SUSPENDED = "subscription.suspended"
NOTIFICATION_DISPATCHED = "notification.dispatched"
NOTIFICATION_FAILED = "notification.failed"


def _utc_iso(dt: datetime | None = None) -> str:
    value = dt or datetime.now(timezone.utc)
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    else:
        value = value.astimezone(timezone.utc)
    return value.strftime("%Y-%m-%dT%H:%M:%SZ")


def build_event_envelope(
    *,
    event_type: str,
    tenant_id,
    payload: dict,
    correlation_id=None,
    event_id=None,
) -> dict:
    """Build a contract-compliant DrFlow RabbitMQ event envelope."""
    resolved_event_id = str(event_id or uuid.uuid4())
    resolved_correlation = str(
        correlation_id or get_current_correlation_id() or uuid.uuid4()
    )
    return {
        "event_id": resolved_event_id,
        "event_type": event_type,
        "event_version": EVENT_VERSION,
        "tenant_id": str(tenant_id),
        "correlation_id": resolved_correlation,
        "timestamp": _utc_iso(),
        "producer": settings.SERVICE_NAME,
        "payload": payload,
    }


def build_tenant_created_payload(tenant) -> dict:
    return {
        "tenant_name": tenant.name,
        "slug": tenant.slug,
        "business_category": tenant.business_category,
        "requires_prepayment": tenant.requires_prepayment,
        "prepayment_amount": str(tenant.prepayment_amount),
        "timezone": tenant.timezone,
        "locale": tenant.locale,
        "status": "active" if tenant.is_active else "inactive",
    }


def build_subscription_activated_payload(subscription) -> dict:
    return {
        "subscription_id": str(subscription.id),
        "plan_code": subscription.plan.code,
        "plan_name": subscription.plan.name,
        "max_customers": subscription.plan.max_customers,
        "monthly_notification_quota": subscription.plan.message_quota,
        "starts_at": _utc_iso(subscription.starts_at),
        "expires_at": _utc_iso(subscription.ends_at),
    }


def build_subscription_suspended_payload(
    subscription, reason: str = "admin_suspended"
) -> dict:
    return {
        "subscription_id": str(subscription.id),
        "reason": reason,
        "suspended_at": _utc_iso(),
    }
