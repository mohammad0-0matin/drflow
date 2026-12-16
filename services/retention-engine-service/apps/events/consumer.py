"""Idempotent RabbitMQ event consumer and domain handlers for retention-engine-service."""

import json
import logging
import uuid
import pika
from django.conf import settings
from django.db import IntegrityError, transaction

from apps.core.models import ActivityLog, TenantSnapshot, record_activity
from apps.events.contracts import (
    NOTIFICATION_DISPATCHED,
    NOTIFICATION_FAILED,
    NOTIFICATION_UNSUBSCRIBED,
    PATIENT_OPTED_OUT,
    SUBSCRIPTION_ACTIVATED,
    SUBSCRIPTION_SUSPENDED,
    TENANT_CREATED,
    TENANT_UPDATED,
)
from apps.events.models import ProcessedEvent
from apps.retention.models import FollowUpSchedule, Patient

logger = logging.getLogger(__name__)

CONSUMED_ROUTING_KEYS = (
    TENANT_CREATED,
    TENANT_UPDATED,
    SUBSCRIPTION_ACTIVATED,
    SUBSCRIPTION_SUSPENDED,
    NOTIFICATION_DISPATCHED,
    NOTIFICATION_FAILED,
    PATIENT_OPTED_OUT,
    NOTIFICATION_UNSUBSCRIBED,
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
            TENANT_UPDATED: _handle_tenant_created,
            SUBSCRIPTION_ACTIVATED: _handle_subscription_activated,
            SUBSCRIPTION_SUSPENDED: _handle_subscription_suspended,
            NOTIFICATION_DISPATCHED: _handle_notification_dispatched,
            NOTIFICATION_FAILED: _handle_notification_failed,
            PATIENT_OPTED_OUT: _handle_patient_opted_out,
            NOTIFICATION_UNSUBSCRIBED: _handle_patient_opted_out,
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
            "business_category": payload.get("business_category", "clinic"),
            "requires_prepayment": bool(payload.get("requires_prepayment", False)),
            "prepayment_amount": payload.get("prepayment_amount") or "0",
            "is_active": is_active,
        },
    )
    record_activity(
        tenant_id=tenant_id,
        actor_type=ActivityLog.ActorType.EVENT_CONSUMER,
        actor_id="tenant-subscription-service",
        action="tenant.snapshot_created",
        description=f"تصویر سازمان «{payload.get('tenant_name', '')}» همگام‌سازی شد.",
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
            "max_customers": int(payload.get("max_customers") or 500),
            "monthly_notification_quota": int(
                payload.get("monthly_notification_quota") or 1000
            ),
        },
    )
    resumed_count = FollowUpSchedule.unscoped.filter(
        tenant_id=tenant_id, status=FollowUpSchedule.Status.PAUSED
    ).update(status=FollowUpSchedule.Status.PENDING)

    record_activity(
        tenant_id=tenant_id,
        actor_type=ActivityLog.ActorType.EVENT_CONSUMER,
        actor_id="tenant-subscription-service",
        action="subscription.activated.synced",
        description="اشتراک سازمان فعال شد و پیگیری‌های متوقف‌شده به حالت انتظار بازگشتند.",
        correlation_id=correlation_id,
        event_id=event_id,
        metadata={
            "plan_code": payload.get("plan_code"),
            "resumed_schedules": resumed_count,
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
    paused_count = FollowUpSchedule.unscoped.filter(
        tenant_id=tenant_id,
        status__in=[
            FollowUpSchedule.Status.PENDING,
            FollowUpSchedule.Status.QUEUED,
        ],
    ).update(status=FollowUpSchedule.Status.PAUSED)

    record_activity(
        tenant_id=tenant_id,
        actor_type=ActivityLog.ActorType.EVENT_CONSUMER,
        actor_id="tenant-subscription-service",
        action="subscription.suspended.synced",
        description="اشتراک سازمان تعلیق شد و زمان‌بندی‌های پیگیری متوقف شدند.",
        correlation_id=correlation_id,
        event_id=event_id,
        metadata={
            "reason": payload.get("reason"),
            "paused_schedules": paused_count,
        },
    )


def _handle_notification_dispatched(
    *, tenant_id: uuid.UUID, event_id: uuid.UUID, correlation_id, payload: dict
) -> None:
    recall_task_id = payload.get("recall_task_id")
    schedule = None
    if recall_task_id:
        try:
            task_uuid = uuid.UUID(str(recall_task_id))
            schedule = (
                FollowUpSchedule.unscoped.select_for_update()
                .filter(id=task_uuid, tenant_id=tenant_id)
                .first()
            )
        except ValueError:
            schedule = None

    if schedule is not None and schedule.status in {
        FollowUpSchedule.Status.QUEUED,
        FollowUpSchedule.Status.PENDING,
    }:
        schedule.status = FollowUpSchedule.Status.SENT
        schedule.last_error = ""
        schedule.save(update_fields=["status", "last_error", "updated_at"])

    record_activity(
        tenant_id=tenant_id,
        actor_type=ActivityLog.ActorType.EVENT_CONSUMER,
        actor_id="notification-service",
        action="notification.dispatched.synced",
        description="وضعیت ارسال یادآور به ارسال‌شده (sent) به‌روزرسانی شد.",
        correlation_id=correlation_id,
        event_id=event_id,
        metadata={
            "recall_task_id": str(recall_task_id) if recall_task_id else None,
            "notification_id": payload.get("notification_id"),
            "channel": payload.get("channel"),
        },
    )


def _handle_notification_failed(
    *, tenant_id: uuid.UUID, event_id: uuid.UUID, correlation_id, payload: dict
) -> None:
    recall_task_id = payload.get("recall_task_id")
    error_code = payload.get("error_code", "UNKNOWN")
    error_message = payload.get("error_message", "")
    schedule = None
    if recall_task_id:
        try:
            task_uuid = uuid.UUID(str(recall_task_id))
            schedule = (
                FollowUpSchedule.unscoped.select_for_update()
                .filter(id=task_uuid, tenant_id=tenant_id)
                .first()
            )
        except ValueError:
            schedule = None

    if schedule is not None:
        schedule.last_error = f"{error_code}: {error_message}".strip(": ")
        schedule.save(update_fields=["last_error", "updated_at"])

    record_activity(
        tenant_id=tenant_id,
        actor_type=ActivityLog.ActorType.EVENT_CONSUMER,
        actor_id="notification-service",
        action="notification.failed.synced",
        description="خطای ارسال یادآور ثبت شد.",
        correlation_id=correlation_id,
        event_id=event_id,
        metadata={
            "recall_task_id": str(recall_task_id) if recall_task_id else None,
            "error_code": error_code,
            "error_message": error_message,
        },
    )


def _handle_patient_opted_out(
    *, tenant_id: uuid.UUID, event_id: uuid.UUID, correlation_id, payload: dict
) -> None:
    patient_id = payload.get("patient_id") or payload.get("customer_id")
    phone = payload.get("phone") or payload.get("recipient_phone")

    qs = Patient.unscoped.filter(tenant_id=tenant_id)
    patient = None
    if patient_id:
        try:
            patient = qs.filter(id=uuid.UUID(str(patient_id))).first()
        except ValueError:
            patient = None
    if patient is None and phone:
        patient = qs.filter(phone=str(phone)).first()

    cancelled_count = 0
    if patient is not None:
        if not patient.opted_out:
            patient.opted_out = True
            patient.save(update_fields=["opted_out", "updated_at"])
        cancelled_count = FollowUpSchedule.unscoped.filter(
            tenant_id=tenant_id,
            patient=patient,
            status__in=[
                FollowUpSchedule.Status.PENDING,
                FollowUpSchedule.Status.QUEUED,
                FollowUpSchedule.Status.PAUSED,
            ],
        ).update(status=FollowUpSchedule.Status.CANCELLED)

    record_activity(
        tenant_id=tenant_id,
        actor_type=ActivityLog.ActorType.EVENT_CONSUMER,
        actor_id="notification-service",
        action="patient.opted_out.synced",
        description="لغو اشتراک پیام بیمار ثبت و پیگیری‌های باز لغو شدند.",
        correlation_id=correlation_id,
        event_id=event_id,
        metadata={
            "patient_id": str(patient.id) if patient else None,
            "cancelled_schedules": cancelled_count,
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
