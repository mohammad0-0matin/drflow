"""Tests for due schedule processing, subscription gating, RabbitMQ publishing, and consumer idempotency."""

from datetime import timedelta
from io import StringIO
from unittest.mock import patch
import uuid
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from apps.core.models import ActivityLog, TenantSnapshot
from apps.events.consumer import InvalidEventError, process_incoming_event
from apps.events.models import ProcessedEvent
from apps.events.publisher import RabbitMQEventPublisher
from apps.retention.models import FollowUpSchedule, Patient, RetentionRule


@override_settings(EVENT_PUBLISHER_ENABLED=True)
class DueScheduleAndPublishingTests(APITestCase):
    def setUp(self):
        self.tenant_id = uuid.uuid4()
        TenantSnapshot.objects.create(
            tenant_id=self.tenant_id,
            tenant_name="کلینیک تخصصی آریا",
            slug="aria-clinic",
            is_active=True,
            subscription_status=TenantSnapshot.SubscriptionStatus.ACTIVE,
        )
        self.patient = Patient.unscoped.create(
            tenant_id=self.tenant_id,
            full_name="مریم رضایی",
            phone="+989121112233",
            email="maryam@example.com",
        )
        self.opted_out_patient = Patient.unscoped.create(
            tenant_id=self.tenant_id,
            full_name="حسین ناصری",
            phone="+989124445566",
            opted_out=True,
        )
        self.rule = RetentionRule.unscoped.create(
            tenant_id=self.tenant_id,
            title="یادآور چکاپ ۳۰ روزه",
            category=RetentionRule.Category.CHECKUP,
            trigger_after_days=30,
            channel=RetentionRule.Channel.SMS,
            template_code="visit_followup_30d",
        )

    @patch("apps.events.publisher.event_publisher.publish")
    def test_process_due_queues_eligible_schedules_and_publishes_reminder_due(
        self, mock_publish
    ):
        due_schedule = FollowUpSchedule.unscoped.create(
            tenant_id=self.tenant_id,
            patient=self.patient,
            rule=self.rule,
            scheduled_for=timezone.now() - timedelta(hours=2),
            status=FollowUpSchedule.Status.PENDING,
        )
        future_schedule = FollowUpSchedule.unscoped.create(
            tenant_id=self.tenant_id,
            patient=self.patient,
            rule=self.rule,
            scheduled_for=timezone.now() + timedelta(days=5),
            status=FollowUpSchedule.Status.PENDING,
        )
        opted_out_due = FollowUpSchedule.unscoped.create(
            tenant_id=self.tenant_id,
            patient=self.opted_out_patient,
            rule=self.rule,
            scheduled_for=timezone.now() - timedelta(hours=1),
            status=FollowUpSchedule.Status.PENDING,
        )

        corr_id = uuid.uuid4()
        with self.captureOnCommitCallbacks(execute=True):
            res = self.client.post(
                "/api/schedules/process-due/",
                data={},
                format="json",
                HTTP_X_TENANT_ID=str(self.tenant_id),
                HTTP_X_CORRELATION_ID=str(corr_id),
            )
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.json()["queued_count"], 1)
        self.assertEqual(res.json()["cancelled_opted_out_count"], 1)

        due_schedule.refresh_from_db()
        future_schedule.refresh_from_db()
        opted_out_due.refresh_from_db()
        self.assertEqual(due_schedule.status, FollowUpSchedule.Status.QUEUED)
        self.assertEqual(future_schedule.status, FollowUpSchedule.Status.PENDING)
        self.assertEqual(opted_out_due.status, FollowUpSchedule.Status.CANCELLED)

        mock_publish.assert_called_once()
        kwargs = mock_publish.call_args.kwargs
        self.assertEqual(kwargs["event_type"], "retention.reminder_due")
        self.assertEqual(str(kwargs["tenant_id"]), str(self.tenant_id))
        self.assertEqual(kwargs["payload"]["recall_task_id"], str(due_schedule.id))
        self.assertEqual(kwargs["payload"]["customer_id"], str(self.patient.id))
        self.assertEqual(kwargs["payload"]["recipient_phone"], "+989121112233")
        self.assertEqual(
            kwargs["payload"]["template_vars"]["clinic_name"], "کلینیک تخصصی آریا"
        )
        self.assertEqual(
            kwargs["payload"]["template_vars"]["token_code"], due_schedule.token_code
        )

    def test_suspended_subscription_blocks_process_due_and_visit_registration(self):
        TenantSnapshot.objects.filter(tenant_id=self.tenant_id).update(
            subscription_status=TenantSnapshot.SubscriptionStatus.SUSPENDED
        )

        res_due = self.client.post(
            "/api/schedules/process-due/",
            data={},
            format="json",
            HTTP_X_TENANT_ID=str(self.tenant_id),
        )
        self.assertEqual(res_due.status_code, status.HTTP_403_FORBIDDEN)

        res_visit = self.client.post(
            "/api/visits/",
            data={"patient_id": str(self.patient.id), "rule_id": str(self.rule.id)},
            format="json",
            HTTP_X_TENANT_ID=str(self.tenant_id),
        )
        self.assertEqual(res_visit.status_code, status.HTTP_403_FORBIDDEN)

    @patch("apps.events.publisher.event_publisher.publish")
    def test_process_due_management_command(self, mock_publish):
        FollowUpSchedule.unscoped.create(
            tenant_id=self.tenant_id,
            patient=self.patient,
            rule=self.rule,
            scheduled_for=timezone.now() - timedelta(minutes=10),
            status=FollowUpSchedule.Status.PENDING,
        )
        out = StringIO()
        with self.captureOnCommitCallbacks(execute=True):
            call_command(
                "process_due_schedules",
                tenant_id=str(self.tenant_id),
                stdout=out,
            )
        self.assertIn("queued=1", out.getvalue())

    @patch("apps.events.publisher.pika.BlockingConnection")
    def test_publisher_handles_rabbitmq_unavailability_gracefully(self, mock_conn):
        mock_conn.side_effect = ConnectionError("RabbitMQ unavailable")
        publisher = RabbitMQEventPublisher()
        envelope = publisher.publish(
            event_type="retention.reminder_due",
            tenant_id=self.tenant_id,
            payload={"recall_task_id": str(uuid.uuid4())},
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


class RetentionConsumerIdempotencyTests(TestCase):
    def setUp(self):
        self.tenant_id = uuid.uuid4()
        self.patient = Patient.unscoped.create(
            tenant_id=self.tenant_id,
            full_name="زهرا حسینی",
            phone="+989127778899",
        )
        self.rule = RetentionRule.unscoped.create(
            tenant_id=self.tenant_id,
            title="پیگیری ۳ ماهه",
            trigger_after_days=90,
        )
        self.schedule = FollowUpSchedule.unscoped.create(
            tenant_id=self.tenant_id,
            patient=self.patient,
            rule=self.rule,
            scheduled_for=timezone.now() + timedelta(days=5),
            status=FollowUpSchedule.Status.PENDING,
        )

    def test_subscription_suspend_and_activate_events_are_idempotent(self):
        # 1. tenant.created
        tenant_evt = {
            "event_id": str(uuid.uuid4()),
            "event_type": "tenant.created",
            "event_version": "1.0",
            "tenant_id": str(self.tenant_id),
            "correlation_id": str(uuid.uuid4()),
            "timestamp": "2026-12-10T06:00:00Z",
            "producer": "tenant-subscription-service",
            "payload": {
                "tenant_name": "کلینیک نور",
                "slug": "noor-clinic",
                "status": "active",
            },
        }
        self.assertEqual(process_incoming_event(tenant_evt)["status"], "processed")
        snap = TenantSnapshot.objects.get(tenant_id=self.tenant_id)
        self.assertEqual(snap.tenant_name, "کلینیک نور")
        self.assertFalse(snap.requires_prepayment)

        # 1b. tenant.updated -> updates prepayment settings on TenantSnapshot
        tenant_updated_evt = {
            "event_id": str(uuid.uuid4()),
            "event_type": "tenant.updated",
            "event_version": "1.0",
            "tenant_id": str(self.tenant_id),
            "correlation_id": str(uuid.uuid4()),
            "timestamp": "2026-12-10T06:02:00Z",
            "producer": "tenant-subscription-service",
            "payload": {
                "tenant_name": "کلینیک نور",
                "slug": "noor-clinic",
                "status": "active",
                "requires_prepayment": True,
                "prepayment_amount": "250000.00",
            },
        }
        self.assertEqual(process_incoming_event(tenant_updated_evt)["status"], "processed")
        snap.refresh_from_db()
        self.assertTrue(snap.requires_prepayment)
        self.assertEqual(str(snap.prepayment_amount), "250000.00")

        # 2. subscription.suspended -> pauses pending schedules
        suspend_evt = {
            "event_id": str(uuid.uuid4()),
            "event_type": "subscription.suspended",
            "event_version": "1.0",
            "tenant_id": str(self.tenant_id),
            "correlation_id": str(uuid.uuid4()),
            "timestamp": "2026-12-10T06:05:00Z",
            "producer": "tenant-subscription-service",
            "payload": {"reason": "subscription_expired"},
        }
        self.assertEqual(process_incoming_event(suspend_evt)["status"], "processed")
        self.assertEqual(process_incoming_event(suspend_evt)["status"], "duplicate")

        self.schedule.refresh_from_db()
        snap.refresh_from_db()
        self.assertEqual(self.schedule.status, FollowUpSchedule.Status.PAUSED)
        self.assertEqual(
            snap.subscription_status, TenantSnapshot.SubscriptionStatus.SUSPENDED
        )

        # 3. subscription.activated -> resumes paused schedules back to pending
        activate_evt = {
            "event_id": str(uuid.uuid4()),
            "event_type": "subscription.activated",
            "event_version": "1.0",
            "tenant_id": str(self.tenant_id),
            "correlation_id": str(uuid.uuid4()),
            "timestamp": "2026-12-10T06:10:00Z",
            "producer": "tenant-subscription-service",
            "payload": {
                "plan_code": "pro_monthly",
                "max_customers": 5000,
                "monthly_notification_quota": 10000,
            },
        }
        self.assertEqual(process_incoming_event(activate_evt)["status"], "processed")
        self.assertEqual(process_incoming_event(activate_evt)["status"], "duplicate")

        self.schedule.refresh_from_db()
        snap.refresh_from_db()
        self.assertEqual(self.schedule.status, FollowUpSchedule.Status.PENDING)
        self.assertEqual(
            snap.subscription_status, TenantSnapshot.SubscriptionStatus.ACTIVE
        )
        self.assertEqual(snap.plan_code, "pro_monthly")

    def test_notification_dispatched_and_failed_are_idempotent(self):
        self.schedule.status = FollowUpSchedule.Status.QUEUED
        self.schedule.save(update_fields=["status", "updated_at"])

        fail_evt = {
            "event_id": str(uuid.uuid4()),
            "event_type": "notification.failed",
            "event_version": "1.0",
            "tenant_id": str(self.tenant_id),
            "correlation_id": str(uuid.uuid4()),
            "timestamp": "2026-12-10T06:12:00Z",
            "producer": "notification-service",
            "payload": {
                "recall_task_id": str(self.schedule.id),
                "error_code": "PROVIDER_TIMEOUT",
                "error_message": "SMS gateway timeout",
            },
        }
        self.assertEqual(process_incoming_event(fail_evt)["status"], "processed")
        self.assertEqual(process_incoming_event(fail_evt)["status"], "duplicate")
        self.schedule.refresh_from_db()
        self.assertIn("PROVIDER_TIMEOUT", self.schedule.last_error)

        dispatch_evt = {
            "event_id": str(uuid.uuid4()),
            "event_type": "notification.dispatched",
            "event_version": "1.0",
            "tenant_id": str(self.tenant_id),
            "correlation_id": str(uuid.uuid4()),
            "timestamp": "2026-12-10T06:15:00Z",
            "producer": "notification-service",
            "payload": {
                "notification_id": str(uuid.uuid4()),
                "recall_task_id": str(self.schedule.id),
                "channel": "sms",
            },
        }
        self.assertEqual(process_incoming_event(dispatch_evt)["status"], "processed")
        self.assertEqual(process_incoming_event(dispatch_evt)["status"], "duplicate")
        self.schedule.refresh_from_db()
        self.assertEqual(self.schedule.status, FollowUpSchedule.Status.SENT)
        self.assertEqual(self.schedule.last_error, "")
        self.assertEqual(
            ActivityLog.objects.for_tenant(self.tenant_id)
            .filter(action="notification.dispatched.synced")
            .count(),
            1,
        )

    def test_patient_opted_out_event_cancels_open_schedules_idempotently(self):
        opt_out_evt = {
            "event_id": str(uuid.uuid4()),
            "event_type": "patient.opted_out",
            "event_version": "1.0",
            "tenant_id": str(self.tenant_id),
            "correlation_id": str(uuid.uuid4()),
            "timestamp": "2026-12-10T06:20:00Z",
            "producer": "notification-service",
            "payload": {
                "patient_id": str(self.patient.id),
            },
        }
        self.assertEqual(process_incoming_event(opt_out_evt)["status"], "processed")
        self.assertEqual(process_incoming_event(opt_out_evt)["status"], "duplicate")

        self.patient.refresh_from_db()
        self.schedule.refresh_from_db()
        self.assertTrue(self.patient.opted_out)
        self.assertEqual(self.schedule.status, FollowUpSchedule.Status.CANCELLED)
        self.assertEqual(ProcessedEvent.objects.count(), 1)

    def test_invalid_event_raises_error_for_dlq(self):
        with self.assertRaises(InvalidEventError):
            process_incoming_event({"event_id": "invalid", "event_type": "x"})
