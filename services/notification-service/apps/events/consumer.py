"""Idempotent RabbitMQ event consumer and domain handlers for notification-service."""

import json
import logging
import uuid
import pika
from django.conf import settings
from django.db import IntegrityError, transaction

from apps.core.models import ActivityLog, TenantSnapshot, record_activity
from apps.events.contracts import (
    CAMPAIGN_BROADCAST_DUE,
    RETENTION_REMINDER_DUE,
    SUBSCRIPTION_ACTIVATED,
    SUBSCRIPTION_SUSPENDED,
    TENANT_CREATED,
)
from apps.events.models import ProcessedEvent
from apps.notifications.models import MessageDispatch
from apps.notifications.services import execute_dispatch, render_notification_body

logger = logging.getLogger(__name__)

CONSUMED_ROUTING_KEYS = (
    TENANT_CREATED,
    SUBSCRIPTION_ACTIVATED,
    SUBSCRIPTION_SUSPENDED,
    RETENTION_REMINDER_DUE,
    CAMPAIGN_BROADCAST_DUE,
)


class InvalidEventError(ValueError):
    """Raised when an incoming RabbitMQ event violates the envelope contract."""


def _parse_uuid(value, field_name: str) -> uuid.UUID:
    try:
        return uuid.UUID(str(value))
    except (TypeError, ValueError) as exc:
        raise InvalidEventError(f"Invalid UUID for {field_name}: {value}") from exc


def process_incoming_event(event: dict) -> dict:
    """
    Process an incoming DrFlow event idempotently inside an atomic DB transaction.
    Returns {"status": "processed" | "duplicate" | "ignored", "event_id": str}.
    """
    if not isinstance(event, dict):
        raise InvalidEventError("Event body must be a JSON object.")

    event_id = _parse_uuid(event.get("event_id"), "event_id")
    event_type = event.get("event_type")
    if not event_type or not isinstance(event_type, str):
        raise InvalidEventError("Missing or invalid event_type.")

    tenant_id = _parse_uuid(event.get("tenant_id"), "tenant_id")
    raw_corr = event.get("correlation_id")
    correlation_id = _parse_uuid(raw_corr, "correlation_id") if raw_corr else None
    payload = event.get("payload")
    if not isinstance(payload, dict):
        raise InvalidEventError("Event payload must be a JSON object.")

    with transaction.atomic():
        if ProcessedEvent.objects.filter(event_id=event_id).exists():
            logger.info(
                "Duplicate event skipped event_id=%s event_type=%s tenant_id=%s",
                event_id,
                event_type,
                tenant_id,
            )
            return {"status": "duplicate", "event_id": str(event_id)}

        try:
            ProcessedEvent.objects.create(
                event_id=event_id,
                event_name=event_type,
                tenant_id=tenant_id,
                correlation_id=correlation_id,
            )
        except IntegrityError:
            return {"status": "duplicate", "event_id": str(event_id)}

        handlers = {
            TENANT_CREATED: _handle_tenant_created,
            SUBSCRIPTION_ACTIVATED: _handle_subscription_activated,
            SUBSCRIPTION_SUSPENDED: _handle_subscription_suspended,
            RETENTION_REMINDER_DUE: _handle_retention_reminder_due,
            CAMPAIGN_BROADCAST_DUE: _handle_campaign_broadcast_due,
        }
        handler = handlers.get(event_type)
        if handler is not None:
            handler(
                tenant_id=tenant_id,
                event_id=event_id,
                correlation_id=correlation_id,
                payload=payload,
            )
            status_result = "processed"
        else:
            status_result = "ignored"

    return {"status": status_result, "event_id": str(event_id)}


def _handle_tenant_created(
    *, tenant_id: uuid.UUID, event_id: uuid.UUID, correlation_id, payload: dict
) -> None:
    is_active = payload.get("status", "active") == "active"
    TenantSnapshot.objects.update_or_create(
        tenant_id=tenant_id,
        defaults={
            "tenant_name": payload.get("tenant_name", ""),
            "slug": payload.get("slug", ""),
            "is_active": is_active,
        },
    )
    record_activity(
        tenant_id=tenant_id,
        actor_type=ActivityLog.ActorType.EVENT_CONSUMER,
        actor_id="tenant-subscription-service",
        action="tenant.snapshot_created",
        description=f"تصویر سازمان «{payload.get('tenant_name', '')}» در سرویس اعلان همگام‌سازی شد.",
        correlation_id=correlation_id,
        event_id=event_id,
        metadata={"slug": payload.get("slug", ""), "is_active": is_active},
    )


def _handle_subscription_activated(
    *, tenant_id: uuid.UUID, event_id: uuid.UUID, correlation_id, payload: dict
) -> None:
    TenantSnapshot.objects.update_or_create(
        tenant_id=tenant_id,
        defaults={
            "is_active": True,
            "subscription_status": TenantSnapshot.SubscriptionStatus.ACTIVE,
            "plan_code": payload.get("plan_code", ""),
            "monthly_notification_quota": int(
                payload.get("monthly_notification_quota") or 1000
            ),
        },
    )
    record_activity(
        tenant_id=tenant_id,
        actor_type=ActivityLog.ActorType.EVENT_CONSUMER,
        actor_id="tenant-subscription-service",
        action="subscription.activated.synced",
        description="اشتراک سازمان در سرویس اعلان فعال و سهمیه ارسال به‌روزرسانی شد.",
        correlation_id=correlation_id,
        event_id=event_id,
        metadata={
            "plan_code": payload.get("plan_code"),
            "monthly_notification_quota": payload.get("monthly_notification_quota"),
        },
    )


def _handle_subscription_suspended(
    *, tenant_id: uuid.UUID, event_id: uuid.UUID, correlation_id, payload: dict
) -> None:
    TenantSnapshot.objects.update_or_create(
        tenant_id=tenant_id,
        defaults={
            "subscription_status": TenantSnapshot.SubscriptionStatus.SUSPENDED,
        },
    )
    blocked_count = MessageDispatch.unscoped.filter(
        tenant_id=tenant_id, status=MessageDispatch.Status.QUEUED
    ).update(
        status=MessageDispatch.Status.BLOCKED,
        error_message="ارسال به دلیل تعلیق اشتراک سازمان مسدود شد.",
    )
    record_activity(
        tenant_id=tenant_id,
        actor_type=ActivityLog.ActorType.EVENT_CONSUMER,
        actor_id="tenant-subscription-service",
        action="subscription.suspended.synced",
        description="اشتراک سازمان تعلیق شد و ارسال‌های جدید مسدود گردید.",
        correlation_id=correlation_id,
        event_id=event_id,
        metadata={
            "reason": payload.get("reason"),
            "blocked_queued_dispatches": blocked_count,
        },
    )


def _handle_retention_reminder_due(
    *, tenant_id: uuid.UUID, event_id: uuid.UUID, correlation_id, payload: dict
) -> None:
    recall_task_id = None
    if payload.get("recall_task_id"):
        try:
            recall_task_id = uuid.UUID(str(payload["recall_task_id"]))
        except ValueError:
            recall_task_id = None

    customer_id = None
    if payload.get("customer_id"):
        try:
            customer_id = uuid.UUID(str(payload["customer_id"]))
        except ValueError:
            customer_id = None

    channel = payload.get("channel") or MessageDispatch.Channel.SMS
    if channel not in {c for c, _ in MessageDispatch.Channel.choices}:
        channel = MessageDispatch.Channel.SMS

    template_code = payload.get("template_code") or "visit_followup_30d"
    rendered_body = render_notification_body(template_code, payload)

    dispatch = MessageDispatch.unscoped.create(
        tenant_id=tenant_id,
        recall_task_id=recall_task_id,
        customer_id=customer_id,
        recipient_phone=payload.get("recipient_phone") or "",
        recipient_email=payload.get("recipient_email") or "",
        channel=channel,
        template_code=template_code,
        payload_json=payload,
        rendered_body=rendered_body,
        status=MessageDispatch.Status.QUEUED,
    )
    execute_dispatch(dispatch, correlation_id=correlation_id)


def _handle_campaign_broadcast_due(
    *, tenant_id: uuid.UUID, event_id: uuid.UUID, correlation_id, payload: dict
) -> None:
    customer_id = None
    if payload.get("patient_id"):
        try:
            customer_id = uuid.UUID(str(payload["patient_id"]))
        except ValueError:
            customer_id = None

    channel = payload.get("channel") or MessageDispatch.Channel.SMS
    if channel not in {c for c, _ in MessageDispatch.Channel.choices}:
        channel = MessageDispatch.Channel.SMS

    rendered_body = (payload.get("message_body") or "").strip()
    if not rendered_body:
        discount_code = payload.get("discount_code") or ""
        discount_percent = payload.get("discount_percent") or ""
        rendered_body = f"تخفیف ویژه {discount_percent}% کلینیک با کد {discount_code}"

    dispatch = MessageDispatch.unscoped.create(
        tenant_id=tenant_id,
        recall_task_id=None,
        customer_id=customer_id,
        recipient_phone=payload.get("recipient_phone") or "",
        recipient_email=payload.get("recipient_email") or "",
        channel=channel,
        template_code="campaign_broadcast",
        payload_json=payload,
        rendered_body=rendered_body,
        status=MessageDispatch.Status.QUEUED,
    )
    execute_dispatch(dispatch, correlation_id=correlation_id)


def start_consumer() -> None:
    """Connect to RabbitMQ, declare exchanges/queues/DLQ, and consume events."""
    params = pika.URLParameters(settings.RABBITMQ_URL)
    connection = pika.BlockingConnection(params)
    channel = connection.channel()

    channel.exchange_declare(
        exchange=settings.RABBITMQ_EXCHANGE, exchange_type="topic", durable=True
    )
    channel.exchange_declare(
        exchange=settings.RABBITMQ_DLX_EXCHANGE, exchange_type="topic", durable=True
    )

    channel.queue_declare(queue=settings.RABBITMQ_DLQ_NAME, durable=True)
    for key in CONSUMED_ROUTING_KEYS:
        channel.queue_bind(
            queue=settings.RABBITMQ_DLQ_NAME,
            exchange=settings.RABBITMQ_DLX_EXCHANGE,
            routing_key=key,
        )

    channel.queue_declare(
        queue=settings.RABBITMQ_QUEUE_NAME,
        durable=True,
        arguments={"x-dead-letter-exchange": settings.RABBITMQ_DLX_EXCHANGE},
    )
    for key in CONSUMED_ROUTING_KEYS:
        channel.queue_bind(
            queue=settings.RABBITMQ_QUEUE_NAME,
            exchange=settings.RABBITMQ_EXCHANGE,
            routing_key=key,
        )

    channel.basic_qos(prefetch_count=10)

    def _on_message(ch, method, properties, body):
        try:
            event = json.loads(body.decode("utf-8"))
            result = process_incoming_event(event)
            logger.info("Consumed event result=%s", result)
            ch.basic_ack(delivery_tag=method.delivery_tag)
        except InvalidEventError as exc:
            logger.error("Poison message sent to DLQ error=%s", exc)
            ch.basic_nack(delivery_tag=method.delivery_tag, requeue=False)
        except Exception as exc:
            logger.exception("Transient error consuming message error=%s", exc)
            ch.basic_nack(delivery_tag=method.delivery_tag, requeue=False)

    channel.basic_consume(
        queue=settings.RABBITMQ_QUEUE_NAME, on_message_callback=_on_message
    )
    logger.info(
        "Started consumer on queue=%s routing_keys=%s",
        settings.RABBITMQ_QUEUE_NAME,
        CONSUMED_ROUTING_KEYS,
    )
    try:
        channel.start_consuming()
    finally:
        if connection.is_open:
            connection.close()
