"""Standard DrFlow event envelope and payload builders for notification-service."""

from datetime import datetime, timezone
import uuid
from django.conf import settings

from apps.core.context import get_current_correlation_id

EVENT_VERSION = "1.0"

# Published events
NOTIFICATION_DISPATCHED = "notification.dispatched"
NOTIFICATION_FAILED = "notification.failed"
NOTIFICATION_UNSUBSCRIBED = "notification.unsubscribed"

# Consumed events
TENANT_CREATED = "tenant.created"
SUBSCRIPTION_ACTIVATED = "subscription.activated"
SUBSCRIPTION_SUSPENDED = "subscription.suspended"
RETENTION_REMINDER_DUE = "retention.reminder_due"
CAMPAIGN_BROADCAST_DUE = "campaign.broadcast_due"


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


def build_notification_dispatched_payload(dispatch) -> dict:
    """Build payload matching notification.dispatched contract in event-contracts.md."""
    return {
        "notification_id": str(dispatch.id),
        "recall_task_id": str(dispatch.recall_task_id)
        if dispatch.recall_task_id
        else None,
        "channel": dispatch.channel,
        "provider": dispatch.provider,
        "provider_message_id": dispatch.provider_message_id,
        "dispatched_at": _utc_iso(dispatch.sent_at),
    }


def build_notification_failed_payload(dispatch, error_code: str = "DELIVERY_FAILED") -> dict:
    """Build payload matching notification.failed contract in event-contracts.md."""
    return {
        "notification_id": str(dispatch.id),
        "recall_task_id": str(dispatch.recall_task_id)
        if dispatch.recall_task_id
        else None,
        "channel": dispatch.channel,
        "error_code": error_code,
        "error_message": dispatch.error_message,
        "failed_at": _utc_iso(),
    }


def build_unsubscribed_payload(pref, customer_id=None) -> dict:
    """Build payload for notification.unsubscribed event."""
    return {
        "preference_id": str(pref.id),
        "customer_id": str(customer_id) if customer_id else None,
        "phone": pref.recipient_phone,
        "email": pref.recipient_email,
        "opted_out": pref.opted_out,
        "unsubscribed_at": _utc_iso(),
    }
