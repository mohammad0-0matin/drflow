"""Tests for RabbitMQ event publishing contracts, safe fallback, and idempotent consumer."""

from datetime import timedelta
from unittest.mock import patch
import uuid
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from apps.core.models import ActivityLog
from apps.events.consumer import InvalidEventError, process_incoming_event
from apps.events.models import ProcessedEvent
from apps.events.publisher import RabbitMQEventPublisher
from apps.subscriptions.models import Subscription, SubscriptionPlan
from apps.tenants.models import Tenant


@override_settings(EVENT_PUBLISHER_ENABLED=True)
class EventPublishingContractTests(APITestCase):
    def setUp(self):
        self.plan = SubscriptionPlan.objects.create(
            name="پلن حرفه‌ای",
            code="pro_monthly",
            monthly_price=1500000,
            message_quota=10000,
            max_users=10,
            max_customers=5000,
        )

    @patch("apps.events.publisher.event_publisher.publish")
    def test_tenant_and_subscription_events_published_with_contract_fields(
        self, mock_publish
    ):
        corr_id = uuid.uuid4()
        with self.captureOnCommitCallbacks(execute=True):
            res_tenant = self.client.post(
                "/api/tenants/",
                data={"name": "کلینیک تخصص آریا", "slug": "aria-spec"},
                format="json",
                HTTP_X_CORRELATION_ID=str(corr_id),
            )
        self.assertEqual(res_tenant.status_code, status.HTTP_201_CREATED)
        tenant_id = res_tenant.json()["id"]

        mock_publish.assert_called_once()
        kwargs = mock_publish.call_args.kwargs
        self.assertEqual(kwargs["event_type"], "tenant.created")
        self.assertEqual(str(kwargs["tenant_id"]), tenant_id)
        self.assertEqual(str(kwargs["correlation_id"]), str(corr_id))
        self.assertEqual(kwargs["payload"]["slug"], "aria-spec")
        self.assertEqual(kwargs["payload"]["status"], "active")

        mock_publish.reset_mock()

        now = timezone.now()
        sub = Subscription.unscoped.create(
            tenant_id=tenant_id,
            plan=self.plan,
            status=Subscription.Status.TRIAL,
            starts_at=now,
            ends_at=now + timedelta(days=7),
        )

        with self.captureOnCommitCallbacks(execute=True):
            res_act = self.client.post(
                f"/api/subscriptions/{sub.id}/activate/",
                data={"duration_days": 30},
                format="json",
                HTTP_X_TENANT_ID=tenant_id,
                HTTP_X_CORRELATION_ID=str(corr_id),
            )
        self.assertEqual(res_act.status_code, status.HTTP_200_OK)
        act_kwargs = mock_publish.call_args.kwargs
        self.assertEqual(act_kwargs["event_type"], "subscription.activated")
        self.assertEqual(act_kwargs["payload"]["plan_code"], "pro_monthly")
        self.assertEqual(act_kwargs["payload"]["monthly_notification_quota"], 10000)
        self.assertEqual(act_kwargs["payload"]["max_customers"], 5000)

        mock_publish.reset_mock()

        with self.captureOnCommitCallbacks(execute=True):
            res_susp = self.client.post(
                f"/api/subscriptions/{sub.id}/suspend/",
                data={"reason": "subscription_expired"},
                format="json",
                HTTP_X_TENANT_ID=tenant_id,
            )
        self.assertEqual(res_susp.status_code, status.HTTP_200_OK)
        susp_kwargs = mock_publish.call_args.kwargs
        self.assertEqual(susp_kwargs["event_type"], "subscription.suspended")
        self.assertEqual(susp_kwargs["payload"]["reason"], "subscription_expired")

    @patch("apps.events.publisher.pika.BlockingConnection")
    def test_publisher_handles_rabbitmq_unavailability_gracefully(self, mock_conn):
        mock_conn.side_effect = ConnectionError("RabbitMQ down")
        publisher = RabbitMQEventPublisher()
        envelope = publisher.publish(
            event_type="tenant.created",
            tenant_id=uuid.uuid4(),
            payload={"tenant_name": "Test"},
        )
        self.assertIsNotNone(envelope)
        for field in (
            "event_id",
            "event_type",
            "event_version",
            "tenant_id",
            "correlation_id",
            "timestamp",
            "producer",
            "payload",
        ):
            self.assertIn(field, envelope)


class EventConsumerIdempotencyTests(TestCase):
    def setUp(self):
        self.tenant = Tenant.objects.create(name="کلینیک تست", slug="test-clinic")
        self.plan = SubscriptionPlan.objects.create(
            name="پایه",
            code="basic",
            monthly_price=100000,
            message_quota=500,
            max_users=5,
            max_customers=500,
        )
        now = timezone.now()
        self.sub = Subscription.unscoped.create(
            tenant_id=self.tenant.id,
            plan=self.plan,
            status=Subscription.Status.ACTIVE,
            starts_at=now,
            ends_at=now + timedelta(days=30),
            used_quota=0,
        )

    def test_notification_dispatched_is_idempotent(self):
        event_id = str(uuid.uuid4())
        corr_id = str(uuid.uuid4())
        event = {
            "event_id": event_id,
            "event_type": "notification.dispatched",
            "event_version": "1.0",
            "tenant_id": str(self.tenant.id),
            "correlation_id": corr_id,
            "timestamp": "2026-12-08T06:15:04Z",
            "producer": "notification-service",
            "payload": {
                "notification_id": str(uuid.uuid4()),
                "recall_task_id": str(uuid.uuid4()),
                "channel": "sms",
            },
        }

        first = process_incoming_event(event)
        self.assertEqual(first["status"], "processed")

        self.sub.refresh_from_db()
        self.assertEqual(self.sub.used_quota, 1)
        self.assertEqual(ProcessedEvent.objects.filter(event_id=event_id).count(), 1)
        self.assertEqual(
            ActivityLog.objects.for_tenant(self.tenant.id)
            .filter(action="notification.dispatched.recorded")
            .count(),
            1,
        )

        # Replay exact same event_id -> must NOT increment quota again
        second = process_incoming_event(event)
        self.assertEqual(second["status"], "duplicate")
        self.sub.refresh_from_db()
        self.assertEqual(self.sub.used_quota, 1)
        self.assertEqual(
            ActivityLog.objects.for_tenant(self.tenant.id)
            .filter(action="notification.dispatched.recorded")
            .count(),
            1,
        )

    def test_notification_failed_logs_without_incrementing_quota_and_is_idempotent(self):
        event_id = str(uuid.uuid4())
        event = {
            "event_id": event_id,
            "event_type": "notification.failed",
            "event_version": "1.0",
            "tenant_id": str(self.tenant.id),
            "correlation_id": str(uuid.uuid4()),
            "timestamp": "2026-12-08T06:16:00Z",
            "producer": "notification-service",
            "payload": {
                "notification_id": str(uuid.uuid4()),
                "channel": "sms",
                "error_code": "PROVIDER_TIMEOUT",
                "error_message": "Timeout",
            },
        }

        res1 = process_incoming_event(event)
        self.assertEqual(res1["status"], "processed")
        self.sub.refresh_from_db()
        self.assertEqual(self.sub.used_quota, 0)
        self.assertEqual(
            ActivityLog.objects.for_tenant(self.tenant.id)
            .filter(action="notification.failed.recorded")
            .count(),
            1,
        )

        res2 = process_incoming_event(event)
        self.assertEqual(res2["status"], "duplicate")
        self.assertEqual(
            ActivityLog.objects.for_tenant(self.tenant.id)
            .filter(action="notification.failed.recorded")
            .count(),
            1,
        )

    def test_invalid_event_raises_error_for_dlq(self):
        with self.assertRaises(InvalidEventError):
            process_incoming_event({"event_id": "bad-uuid", "event_type": "x"})
