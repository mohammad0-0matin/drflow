"""Idempotent RabbitMQ event consumer and domain handlers."""

import json
import logging
import uuid
import pika
from django.conf import settings
from django.db import IntegrityError, transaction

from apps.core.models import ActivityLog, record_activity
from apps.events.contracts import NOTIFICATION_DISPATCHED, NOTIFICATION_FAILED
from apps.events.models import ProcessedEvent
from apps.subscriptions.models import Subscription

logger = logging.getLogger(__name__)

CONSUMED_ROUTING_KEYS = (NOTIFICATION_DISPATCHED, NOTIFICATION_FAILED)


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
            logger.info(
                "Concurrent duplicate event skipped event_id=%s event_type=%s",
                event_id,
                event_type,
            )
            return {"status": "duplicate", "event_id": str(event_id)}

        if event_type == NOTIFICATION_DISPATCHED:
            _handle_notification_dispatched(
                tenant_id=tenant_id,
                event_id=event_id,
                correlation_id=correlation_id,
                payload=payload,
            )
            status_result = "processed"
        elif event_type == NOTIFICATION_FAILED:
            _handle_notification_failed(
                tenant_id=tenant_id,
                event_id=event_id,
                correlation_id=correlation_id,
                payload=payload,
            )
            status_result = "processed"
        else:
            status_result = "ignored"

    return {"status": status_result, "event_id": str(event_id)}


def _handle_notification_dispatched(
    *, tenant_id: uuid.UUID, event_id: uuid.UUID, correlation_id, payload: dict
) -> None:
    sub = (
        Subscription.unscoped.select_for_update()
        .select_related("plan")
        .filter(
            tenant_id=tenant_id,
            status__in=[Subscription.Status.ACTIVE, Subscription.Status.TRIAL],
        )
        .order_by("-starts_at")
        .first()
    )
    if sub is not None:
        sub.used_quota += 1
        sub.save(update_fields=["used_quota", "updated_at"])

    record_activity(
        tenant_id=tenant_id,
        actor_type=ActivityLog.ActorType.EVENT_CONSUMER,
        actor_id="notification-service",
        action="notification.dispatched.recorded",
        description="ارسال اعلان ثبت شد و مصرف سهمیه اشتراک به‌روزرسانی گردید.",
        correlation_id=correlation_id,
        event_id=event_id,
        metadata={
            "notification_id": payload.get("notification_id"),
            "recall_task_id": payload.get("recall_task_id"),
            "channel": payload.get("channel"),
            "used_quota": sub.used_quota if sub else None,
        },
    )


def _handle_notification_failed(
    *, tenant_id: uuid.UUID, event_id: uuid.UUID, correlation_id, payload: dict
) -> None:
    record_activity(
        tenant_id=tenant_id,
        actor_type=ActivityLog.ActorType.EVENT_CONSUMER,
        actor_id="notification-service",
        action="notification.failed.recorded",
        description="خطای ارسال اعلان در گزارش فعالیت مستأجر ثبت شد.",
        correlation_id=correlation_id,
        event_id=event_id,
        metadata={
            "notification_id": payload.get("notification_id"),
            "recall_task_id": payload.get("recall_task_id"),
            "channel": payload.get("channel"),
            "error_code": payload.get("error_code"),
            "error_message": payload.get("error_message"),
        },
    )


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
