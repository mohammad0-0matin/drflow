"""Integration tests for notification-service DRF APIs and public unsubscribe."""

from unittest.mock import patch
import uuid
from django.test import override_settings
from rest_framework import status
from rest_framework.test import APITestCase

from apps.core.models import ActivityLog
from apps.notifications.models import (
    DeliveryLog,
    MessageDispatch,
    NotificationPreference,
)


@override_settings(EVENT_PUBLISHER_ENABLED=True)
class NotificationAPITests(APITestCase):
    def setUp(self):
        self.tenant_a = uuid.uuid4()
        self.tenant_b = uuid.uuid4()

        self.pref_a = NotificationPreference.unscoped.create(
            tenant_id=self.tenant_a,
            recipient_phone="+989121234567",
            recipient_email="sara@example.com",
        )
        self.pref_b = NotificationPreference.unscoped.create(
            tenant_id=self.tenant_b,
            recipient_phone="+989129998877",
        )
        self.dispatch_failed_a = MessageDispatch.unscoped.create(
            tenant_id=self.tenant_a,
            recall_task_id=uuid.uuid4(),
            recipient_phone="+989121234567",
            channel=MessageDispatch.Channel.SMS,
            status=MessageDispatch.Status.FAILED,
            payload_json={"simulate_failure": True, "customer_name": "سارا"},
            error_message="Timeout",
        )
        self.dispatch_b = MessageDispatch.unscoped.create(
            tenant_id=self.tenant_b,
            recipient_phone="+989129998877",
            channel=MessageDispatch.Channel.SMS,
            status=MessageDispatch.Status.SENT,
        )

    def _headers(self, tenant_id, correlation_id=None):
        headers = {"HTTP_X_TENANT_ID": str(tenant_id)}
        if correlation_id:
            headers["HTTP_X_CORRELATION_ID"] = str(correlation_id)
        return headers

    def test_health_endpoints(self):
        for path in ("/api/health/", "/health/"):
            res = self.client.get(path)
            self.assertEqual(res.status_code, status.HTTP_200_OK)
            self.assertEqual(res.json()["status"], "ok")
            self.assertEqual(res.json()["service"], "notification-service")
            self.assertEqual(res.json()["database"], "ok")

    def test_missing_or_invalid_tenant_header_rejected(self):
        for endpoint in (
            "/api/dispatches/",
            "/api/preferences/",
            "/api/activity-logs/",
        ):
            res = self.client.get(endpoint)
            self.assertEqual(res.status_code, status.HTTP_403_FORBIDDEN)

        res_bad = self.client.get("/api/dispatches/", HTTP_X_TENANT_ID="bad-uuid")
        self.assertEqual(res_bad.status_code, status.HTTP_400_BAD_REQUEST)

    def test_cross_tenant_isolation_on_dispatches_and_preferences(self):
        res_list = self.client.get("/api/dispatches/", **self._headers(self.tenant_a))
        self.assertEqual(res_list.status_code, status.HTTP_200_OK)
        self.assertEqual(res_list.json()["count"], 1)
        self.assertEqual(
            res_list.json()["results"][0]["id"], str(self.dispatch_failed_a.id)
        )

        # Cannot access Tenant B dispatch
        res_cross = self.client.get(
            f"/api/dispatches/{self.dispatch_b.id}/", **self._headers(self.tenant_a)
        )
        self.assertEqual(res_cross.status_code, status.HTTP_404_NOT_FOUND)

        # Cannot access Tenant B preference
        res_cross_pref = self.client.get(
            f"/api/preferences/{self.pref_b.id}/", **self._headers(self.tenant_a)
        )
        self.assertEqual(res_cross_pref.status_code, status.HTTP_404_NOT_FOUND)

        # Mismatched tenant_id in preference body rejected
        res_mismatch = self.client.post(
            "/api/preferences/",
            data={
                "tenant_id": str(self.tenant_b),
                "recipient_phone": "+989120001122",
            },
            format="json",
            **self._headers(self.tenant_a),
        )
        self.assertEqual(res_mismatch.status_code, status.HTTP_403_FORBIDDEN)

    @patch("apps.events.publisher.event_publisher.publish")
    def test_retry_and_mark_delivered_actions(self, mock_publish):
        with self.captureOnCommitCallbacks(execute=True):
            res_retry = self.client.post(
                f"/api/dispatches/{self.dispatch_failed_a.id}/retry/",
                data={"clear_simulated_failure": True},
                format="json",
                **self._headers(self.tenant_a),
            )
        self.assertEqual(res_retry.status_code, status.HTTP_200_OK)
        self.assertEqual(res_retry.json()["status"], MessageDispatch.Status.SENT)
        self.assertEqual(res_retry.json()["retry_count"], 1)
        self.assertEqual(
            DeliveryLog.objects.for_tenant(self.tenant_a)
            .filter(dispatch=self.dispatch_failed_a)
            .count(),
            1,
        )

        mock_publish.assert_called_once()
        self.assertEqual(
            mock_publish.call_args.kwargs["event_type"], "notification.dispatched"
        )

        # Mark delivered
        res_deliv = self.client.post(
            f"/api/dispatches/{self.dispatch_failed_a.id}/mark-delivered/",
            data={},
            format="json",
            **self._headers(self.tenant_a),
        )
        self.assertEqual(res_deliv.status_code, status.HTTP_200_OK)
        self.assertEqual(res_deliv.json()["status"], MessageDispatch.Status.DELIVERED)
        self.assertEqual(len(res_deliv.json()["delivery_logs"]), 2)

    @patch("apps.events.publisher.event_publisher.publish")
    def test_public_unsubscribe_by_token_and_contact_publishes_event(self, mock_publish):
        queued_dispatch = MessageDispatch.unscoped.create(
            tenant_id=self.tenant_a,
            recipient_phone="+989121234567",
            channel=MessageDispatch.Channel.SMS,
            status=MessageDispatch.Status.QUEUED,
        )

        # Public GET by token
        res_get = self.client.get(
            f"/api/public/unsubscribe/{self.pref_a.unsubscribe_token}/"
        )
        self.assertEqual(res_get.status_code, status.HTTP_200_OK)
        self.assertFalse(res_get.json()["opted_out"])

        # Public POST by token
        with self.captureOnCommitCallbacks(execute=True):
            res_post = self.client.post(
                f"/api/public/unsubscribe/{self.pref_a.unsubscribe_token}/"
            )
        self.assertEqual(res_post.status_code, status.HTTP_200_OK)
        self.assertTrue(res_post.json()["opted_out"])

        self.pref_a.refresh_from_db()
        queued_dispatch.refresh_from_db()
        self.assertTrue(self.pref_a.opted_out)
        self.assertEqual(queued_dispatch.status, MessageDispatch.Status.BLOCKED)

        mock_publish.assert_called_once()
        self.assertEqual(
            mock_publish.call_args.kwargs["event_type"], "notification.unsubscribed"
        )
        self.assertEqual(
            ActivityLog.objects.for_tenant(self.tenant_a)
            .filter(action="notification.unsubscribed")
            .count(),
            1,
        )

        # Also test public POST /api/public/unsubscribe/ by tenant_id + phone for new contact
        mock_publish.reset_mock()
        with self.captureOnCommitCallbacks(execute=True):
            res_contact = self.client.post(
                "/api/public/unsubscribe/",
                data={
                    "tenant_id": str(self.tenant_a),
                    "recipient_phone": "+989125550000",
                },
                format="json",
            )
        self.assertEqual(res_contact.status_code, status.HTTP_200_OK)
        self.assertTrue(res_contact.json()["opted_out"])
        mock_publish.assert_called_once()
