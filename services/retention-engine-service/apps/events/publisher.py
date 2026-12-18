"""RabbitMQ topic exchange publisher with safe error handling."""

import json
import logging
import pika
from django.conf import settings

from apps.events.contracts import build_event_envelope

logger = logging.getLogger(__name__)


class RabbitMQEventPublisher:
    """Publishes DrFlow retention events onto the drflow.events topic exchange."""

    def publish(
        self,
        *,
        event_type: str,
        tenant_id,
        payload: dict,
        correlation_id=None,
        event_id=None,
    ) -> dict | None:
        envelope = build_event_envelope(
            event_type=event_type,
            tenant_id=tenant_id,
            payload=payload,
            correlation_id=correlation_id,
            event_id=event_id,
        )

        if not getattr(settings, "EVENT_PUBLISHER_ENABLED", True):
            logger.info(
                "Event publishing disabled; skipped event_type=%s event_id=%s tenant_id=%s",
                event_type,
                envelope["event_id"],
                envelope["tenant_id"],
            )
            return envelope

        try:
            params = pika.URLParameters(settings.RABBITMQ_URL)
            params.socket_timeout = 3
            params.blocked_connection_timeout = 3
            connection = pika.BlockingConnection(params)
            try:
                channel = connection.channel()
                channel.exchange_declare(
                    exchange=settings.RABBITMQ_EXCHANGE,
                    exchange_type="topic",
                    durable=True,
                )
                channel.basic_publish(
                    exchange=settings.RABBITMQ_EXCHANGE,
                    routing_key=event_type,
                    body=json.dumps(envelope, ensure_ascii=False).encode("utf-8"),
                    properties=pika.BasicProperties(
                        content_type="application/json",
                        delivery_mode=2,
                        message_id=envelope["event_id"],
                        correlation_id=envelope["correlation_id"],
                        type=event_type,
                    ),
                )
                logger.info(
                    "Published event_type=%s event_id=%s tenant_id=%s correlation_id=%s",
                    event_type,
                    envelope["event_id"],
                    envelope["tenant_id"],
                    envelope["correlation_id"],
                )
            finally:
                if connection.is_open:
                    connection.close()
        except Exception as exc:
            logger.warning(
                "Failed to publish event_type=%s event_id=%s tenant_id=%s error=%s",
                event_type,
                envelope["event_id"],
                envelope["tenant_id"],
                exc,
            )

        return envelope


event_publisher = RabbitMQEventPublisher()


def publish_event(
    *, event_type: str, tenant_id, payload: dict, correlation_id=None, event_id=None
):
    return event_publisher.publish(
        event_type=event_type,
        tenant_id=tenant_id,
        payload=payload,
        correlation_id=correlation_id,
        event_id=event_id,
    )
