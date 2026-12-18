"""Tests for RabbitMQ consumer, dispatch blocking rules, event publishing, and idempotency."""

from unittest.mock import patch
import uuid
from django.test import TestCase, override_settings

from apps.core.models import ActivityLog, TenantSnapshot
from apps.events.consumer import InvalidEventError, process_incoming_event
from apps.events.models import ProcessedEvent
from apps.events.publisher import RabbitMQEventPublisher
from apps.notifications.models import (
    DeliveryLog,
    MessageDispatch,
    NotificationPreference,
)


@override_settings(EVENT_PUBLISHER_ENABLED=True)
class NotificationEventConsumerTests(TestCase):
    def setUp(self):
        self.tenant_id = uuid.uuid4()
        TenantSnapshot.objects.create(
            tenant_id=self.tenant_id,
            tenant_name="کلینیک تخصصی آریا",
            slug="aria-clinic",
            is_active=True,
            subscription_status=TenantSnapshot.SubscriptionStatus.ACTIVE,
            monthly_notification_quota=100,
            used_monthly_quota=0,
        )

    def _reminder_due_event(
        self,
        *,
        event_id=None,
        phone="+989121234567",
        email="sara@example.com",
        channel="sms",
        extra_payload=None,
    ):
        payload = {
            "recall_task_id": str(uuid.uuid4()),
            "customer_id": str(uuid.uuid4()),
            "customer_name": "سارا محمدی",
            "recipient_phone": phone,
            "recipient_email": email,
            "channel": channel,
            "template_code": "visit_followup_30d",
            "template_vars": {
                "customer_name": "سارا محمدی",
                "clinic_name": "کلینیک تخصصی آریا",
                "days_since_last_visit": 30,
                "token_code": "ABC123",
                "discount_code": "DRF-ABC123",
            },
        }
        if extra_payload:
            payload.update(extra_payload)
        return {
            "event_id": str(event_id or uuid.uuid4()),
            "event_type": "retention.reminder_due",
            "event_version": "1.0",
            "tenant_id": str(self.tenant_id),
            "correlation_id": str(uuid.uuid4()),
            "timestamp": "2026-12-10T06:15:00Z",
            "producer": "retention-engine-service",
            "payload": payload,
        }

    @patch("apps.events.publisher.event_publisher.publish")
    def test_retention_reminder_due_dispatches_and_is_idempotent(self, mock_publish):
        event = self._reminder_due_event()

        with self.captureOnCommitCallbacks(execute=True):
            res1 = process_incoming_event(event)
        self.assertEqual(res1["status"], "processed")

        self.assertEqual(
            MessageDispatch.objects.for_tenant(self.tenant_id).count(), 1
        )
        dispatch = MessageDispatch.objects.for_tenant(self.tenant_id).first()
        self.assertEqual(dispatch.status, MessageDispatch.Status.SENT)
        self.assertIn("سارا محمدی", dispatch.rendered_body)
        self.assertIn("DRF-ABC123", dispatch.rendered_body)
        pref = NotificationPreference.objects.for_tenant(self.tenant_id).get(
            recipient_phone=dispatch.recipient_phone
        )
        self.assertIn(pref.unsubscribe_token, dispatch.rendered_body)
        self.assertEqual(
            DeliveryLog.objects.for_tenant(self.tenant_id)
            .filter(dispatch=dispatch, status=MessageDispatch.Status.SENT)
            .count(),
            1,
        )

        snap = TenantSnapshot.objects.get(tenant_id=self.tenant_id)
        self.assertEqual(snap.used_monthly_quota, 1)

        mock_publish.assert_called_once()
        pub_kwargs = mock_publish.call_args.kwargs
        self.assertEqual(pub_kwargs["event_type"], "notification.dispatched")
        self.assertEqual(str(pub_kwargs["tenant_id"]), str(self.tenant_id))
        self.assertEqual(
            pub_kwargs["payload"]["recall_task_id"], event["payload"]["recall_task_id"]
        )

        # Replay same event_id -> duplicate skipped, no second dispatch or publish
        mock_publish.reset_mock()
        with self.captureOnCommitCallbacks(execute=True):
            res2 = process_incoming_event(event)
        self.assertEqual(res2["status"], "duplicate")
        self.assertEqual(
            MessageDispatch.objects.for_tenant(self.tenant_id).count(), 1
        )
        mock_publish.assert_not_called()

    @patch("apps.events.publisher.event_publisher.publish")
    def test_blocked_when_recipient_opted_out(self, mock_publish):
        NotificationPreference.unscoped.create(
            tenant_id=self.tenant_id,
            recipient_phone="+989121234567",
            opted_out=True,
        )
        event = self._reminder_due_event(phone="+989121234567")

        with self.captureOnCommitCallbacks(execute=True):
            res = process_incoming_event(event)
        self.assertEqual(res["status"], "processed")

        dispatch = MessageDispatch.objects.for_tenant(self.tenant_id).first()
        self.assertEqual(dispatch.status, MessageDispatch.Status.BLOCKED)
        self.assertEqual(
            DeliveryLog.objects.for_tenant(self.tenant_id)
            .filter(dispatch=dispatch, status=MessageDispatch.Status.BLOCKED)
            .count(),
            1,
        )
        self.assertEqual(
            ActivityLog.objects.for_tenant(self.tenant_id)
            .filter(action="notification.blocked")
            .count(),
            1,
        )
        mock_publish.assert_not_called()

    @patch("apps.events.publisher.event_publisher.publish")
    def test_blocked_when_subscription_suspended_and_unblocked_on_reactivation(
        self, mock_publish
    ):
        suspend_evt = {
            "event_id": str(uuid.uuid4()),
            "event_type": "subscription.suspended",
            "event_version": "1.0",
            "tenant_id": str(self.tenant_id),
            "correlation_id": str(uuid.uuid4()),
            "timestamp": "2026-12-10T06:10:00Z",
            "producer": "tenant-subscription-service",
            "payload": {"reason": "subscription_expired"},
        }
        self.assertEqual(process_incoming_event(suspend_evt)["status"], "processed")
        self.assertEqual(process_incoming_event(suspend_evt)["status"], "duplicate")

        with self.captureOnCommitCallbacks(execute=True):
            process_incoming_event(self._reminder_due_event())

        blocked_dispatch = MessageDispatch.objects.for_tenant(self.tenant_id).first()
        self.assertEqual(blocked_dispatch.status, MessageDispatch.Status.BLOCKED)
        mock_publish.assert_not_called()

        # Reactivate subscription -> next reminder dispatches successfully
        activate_evt = {
            "event_id": str(uuid.uuid4()),
            "event_type": "subscription.activated",
            "event_version": "1.0",
            "tenant_id": str(self.tenant_id),
            "correlation_id": str(uuid.uuid4()),
            "timestamp": "2026-12-10T06:20:00Z",
            "producer": "tenant-subscription-service",
            "payload": {
                "plan_code": "pro_monthly",
                "monthly_notification_quota": 5000,
            },
        }
        self.assertEqual(process_incoming_event(activate_evt)["status"], "processed")

        with self.captureOnCommitCallbacks(execute=True):
            process_incoming_event(self._reminder_due_event())
        self.assertEqual(
            MessageDispatch.objects.for_tenant(self.tenant_id)
            .filter(status=MessageDispatch.Status.SENT)
            .count(),
            1,
        )
        mock_publish.assert_called_once()

    @patch("apps.events.publisher.event_publisher.publish")
    def test_provider_failure_records_failed_and_publishes_notification_failed(
        self, mock_publish
    ):
        event = self._reminder_due_event(
            extra_payload={
                "simulate_failure": True,
                "simulate_error_code": "PROVIDER_TIMEOUT",
            }
        )
        with self.captureOnCommitCallbacks(execute=True):
            process_incoming_event(event)

        dispatch = MessageDispatch.objects.for_tenant(self.tenant_id).first()
        self.assertEqual(dispatch.status, MessageDispatch.Status.FAILED)
        mock_publish.assert_called_once()
        self.assertEqual(
            mock_publish.call_args.kwargs["event_type"], "notification.failed"
        )
        self.assertEqual(
            mock_publish.call_args.kwargs["payload"]["error_code"], "PROVIDER_TIMEOUT"
        )

    @patch("apps.events.publisher.pika.BlockingConnection")
    def test_publisher_handles_rabbitmq_unavailability_gracefully(self, mock_conn):
        mock_conn.side_effect = ConnectionError("RabbitMQ unavailable")
        publisher = RabbitMQEventPublisher()
        envelope = publisher.publish(
            event_type="notification.dispatched",
            tenant_id=self.tenant_id,
            payload={"notification_id": str(uuid.uuid4())},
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

    def test_invalid_event_raises_error_for_dlq(self):
        with self.assertRaises(InvalidEventError):
            process_incoming_event({"event_id": "bad", "event_type": "x"})
        self.assertEqual(ProcessedEvent.objects.count(), 0)

    @patch("apps.events.publisher.event_publisher.publish")
    def test_campaign_broadcast_due_dispatches_and_is_idempotent(self, mock_publish):
        event_id = uuid.uuid4()
        event = {
            "event_id": str(event_id),
            "event_type": "campaign.broadcast_due",
            "event_version": "1.0",
            "tenant_id": str(self.tenant_id),
            "correlation_id": str(uuid.uuid4()),
            "timestamp": "2026-12-18T12:00:00Z",
            "producer": "retention-engine-service",
            "payload": {
                "campaign_id": str(uuid.uuid4()),
                "patient_id": str(uuid.uuid4()),
                "patient_name": "سارا محمدی",
                "recipient_phone": "+989121234567",
                "channel": "sms",
                "discount_percent": 20,
                "discount_code": "FLASH20",
                "expires_at": "2026-12-25T12:00:00Z",
                "message_body": "سارا عزیز، ۲۰٪ تخفیف با کد FLASH20",
            },
        }

        with self.captureOnCommitCallbacks(execute=True):
            res1 = process_incoming_event(event)
        self.assertEqual(res1["status"], "processed")
        self.assertEqual(MessageDispatch.objects.for_tenant(self.tenant_id).count(), 1)
        dispatch = MessageDispatch.objects.for_tenant(self.tenant_id).first()
        self.assertEqual(dispatch.template_code, "campaign_broadcast")
        self.assertEqual(dispatch.status, MessageDispatch.Status.SENT)
        self.assertIn("FLASH20", dispatch.rendered_body)
        self.assertIn("لغو پیامک", dispatch.rendered_body)
        self.assertEqual(DeliveryLog.objects.for_tenant(self.tenant_id).count(), 1)
        mock_publish.assert_called_once()

        # Duplicate event_id must be ignored idempotently
        with self.captureOnCommitCallbacks(execute=True):
            res2 = process_incoming_event(event)
        self.assertEqual(res2["status"], "duplicate")
        self.assertEqual(MessageDispatch.objects.for_tenant(self.tenant_id).count(), 1)

    @patch("apps.events.publisher.event_publisher.publish")
    def test_campaign_broadcast_due_blocks_opted_out_recipient(self, mock_publish):
        NotificationPreference.objects.create(
            tenant_id=self.tenant_id,
            recipient_phone="+989129998877",
            opted_out=True,
        )
        event = {
            "event_id": str(uuid.uuid4()),
            "event_type": "campaign.broadcast_due",
            "event_version": "1.0",
            "tenant_id": str(self.tenant_id),
            "correlation_id": str(uuid.uuid4()),
            "timestamp": "2026-12-18T12:00:00Z",
            "producer": "retention-engine-service",
            "payload": {
                "campaign_id": str(uuid.uuid4()),
                "patient_id": str(uuid.uuid4()),
                "patient_name": "کاربر لغو کرده",
                "recipient_phone": "+989129998877",
                "channel": "sms",
                "discount_percent": 20,
                "discount_code": "FLASH20",
                "expires_at": "2026-12-25T12:00:00Z",
                "message_body": "پیام تخفیف",
            },
        }
        with self.captureOnCommitCallbacks(execute=True):
            res = process_incoming_event(event)
        self.assertEqual(res["status"], "processed")
        dispatch = MessageDispatch.objects.for_tenant(self.tenant_id).first()
        self.assertEqual(dispatch.status, MessageDispatch.Status.BLOCKED)
        mock_publish.assert_not_called()

