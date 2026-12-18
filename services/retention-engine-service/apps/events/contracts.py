"""Standard DrFlow event envelope and payload builders for retention-engine-service."""

from datetime import datetime, timezone
import uuid
from django.conf import settings

from apps.core.context import get_current_correlation_id

EVENT_VERSION = "1.0"

# Published events
RETENTION_REMINDER_DUE = "retention.reminder_due"
RETENTION_CONVERSION_RECORDED = "retention.conversion_recorded"
CAMPAIGN_BROADCAST_DUE = "campaign.broadcast_due"

# Consumed events
TENANT_CREATED = "tenant.created"
TENANT_UPDATED = "tenant.updated"
SUBSCRIPTION_ACTIVATED = "subscription.activated"
SUBSCRIPTION_SUSPENDED = "subscription.suspended"
NOTIFICATION_DISPATCHED = "notification.dispatched"
NOTIFICATION_FAILED = "notification.failed"
PATIENT_OPTED_OUT = "patient.opted_out"
NOTIFICATION_UNSUBSCRIBED = "notification.unsubscribed"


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


def build_reminder_due_payload(schedule, clinic_name: str = "") -> dict:
    """Build payload matching retention.reminder_due contract in event-contracts.md."""
    patient = schedule.patient
    rule = schedule.rule
    return {
        "recall_task_id": str(schedule.id),
        "customer_id": str(patient.id),
        "customer_name": patient.full_name,
        "recipient_phone": patient.phone,
        "recipient_email": patient.email,
        "channel": rule.channel,
        "template_code": rule.template_code,
        "template_vars": {
            "customer_name": patient.full_name,
            "clinic_name": clinic_name or "کلینیک",
            "days_since_last_visit": rule.trigger_after_days,
            "token_code": schedule.token_code,
            "discount_code": schedule.discount_code,
        },
    }


def build_conversion_recorded_payload(conversion) -> dict:
    """Build payload for retention.conversion_recorded event."""
    schedule = conversion.schedule
    return {
        "conversion_id": str(conversion.id),
        "schedule_id": str(schedule.id),
        "patient_id": str(conversion.patient_id),
        "token_code": schedule.token_code,
        "revenue_amount": str(conversion.revenue_amount),
        "cost_amount": str(conversion.cost_amount),
        "converted_at": _utc_iso(conversion.converted_at),
    }


def build_campaign_broadcast_due_payload(
    *,
    campaign,
    patient,
    message_body: str,
    idempotency_key: str,
) -> dict:
    """Build payload for campaign.broadcast_due event."""
    return {
        "idempotency_key": idempotency_key,
        "campaign_id": str(campaign.id),
        "patient_id": str(patient.id),
        "patient_name": patient.full_name,
        "recipient_phone": patient.phone,
        "recipient_email": patient.email,
        "channel": "sms",
        "discount_percent": campaign.discount_percent,
        "discount_code": campaign.discount_code,
        "expires_at": _utc_iso(campaign.expires_at),
        "message_body": message_body,
    }
