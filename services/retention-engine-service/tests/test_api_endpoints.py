"""Integration tests for DRF APIs, visit registration, public token conversion, and ROI."""

from datetime import timedelta
from unittest.mock import patch
import uuid
from django.test import override_settings
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from apps.core.models import ActivityLog
from apps.retention.models import (
    FollowUpSchedule,
    Patient,
    RetentionRule,
    ReturnConversion,
)


@override_settings(EVENT_PUBLISHER_ENABLED=True)
class RetentionAPITests(APITestCase):
    def setUp(self):
        self.tenant_a = uuid.uuid4()
        self.tenant_b = uuid.uuid4()

        self.patient_a = Patient.unscoped.create(
            tenant_id=self.tenant_a,
            full_name="سارا محمدی",
            phone="+989121234567",
            email="sara@example.com",
        )
        self.patient_b = Patient.unscoped.create(
            tenant_id=self.tenant_b,
            full_name="رضا کریمی",
            phone="+989129998877",
        )
        self.rule_a = RetentionRule.unscoped.create(
            tenant_id=self.tenant_a,
            title="پیگیری ۳۰ روزه زیبایی",
            category=RetentionRule.Category.BEAUTY,
            trigger_after_days=30,
            discount_code_prefix="BEAUTY",
            estimated_cost=25000,
            is_active=True,
        )
        self.rule_b = RetentionRule.unscoped.create(
            tenant_id=self.tenant_b,
            title="چکاپ ب",
            category=RetentionRule.Category.CHECKUP,
            trigger_after_days=60,
            is_active=True,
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
            self.assertEqual(res.json()["service"], "retention-engine-service")
            self.assertEqual(res.json()["database"], "ok")

    def test_missing_or_invalid_tenant_header_rejected(self):
        for endpoint in (
            "/api/patients/",
            "/api/retention-rules/",
            "/api/schedules/",
            "/api/analytics/roi/",
            "/api/activity-logs/",
        ):
            res = self.client.get(endpoint)
            self.assertEqual(res.status_code, status.HTTP_403_FORBIDDEN)

        res_bad = self.client.get("/api/patients/", HTTP_X_TENANT_ID="invalid-uuid")
        self.assertEqual(res_bad.status_code, status.HTTP_400_BAD_REQUEST)

    def test_cross_tenant_isolation_on_patients_and_rules(self):
        res_list = self.client.get("/api/patients/", **self._headers(self.tenant_a))
        self.assertEqual(res_list.status_code, status.HTTP_200_OK)
        self.assertEqual(res_list.json()["count"], 1)
        self.assertEqual(res_list.json()["results"][0]["id"], str(self.patient_a.id))

        res_cross = self.client.get(
            f"/api/patients/{self.patient_b.id}/", **self._headers(self.tenant_a)
        )
        self.assertEqual(res_cross.status_code, status.HTTP_404_NOT_FOUND)

        res_mismatch = self.client.post(
            "/api/patients/",
            data={
                "tenant_id": str(self.tenant_b),
                "full_name": "نفوذ",
                "phone": "09120001122",
            },
            format="json",
            **self._headers(self.tenant_a),
        )
        self.assertEqual(res_mismatch.status_code, status.HTTP_403_FORBIDDEN)

    @patch("apps.events.publisher.event_publisher.publish")
    def test_register_visit_public_token_conversion_and_roi_analytics(
        self, mock_publish
    ):
        visit_time = timezone.now() - timedelta(days=31)
        corr_id = uuid.uuid4()
        res_visit = self.client.post(
            "/api/visits/",
            data={
                "patient_id": str(self.patient_a.id),
                "rule_id": str(self.rule_a.id),
                "visit_date": visit_time.isoformat(),
            },
            format="json",
            **self._headers(self.tenant_a, corr_id),
        )
        self.assertEqual(res_visit.status_code, status.HTTP_201_CREATED)
        self.assertEqual(res_visit.json()["created_count"], 1)
        sched_data = res_visit.json()["schedules"][0]
        token_code = sched_data["token_code"]
        self.assertTrue(sched_data["discount_code"].startswith("BEAUTY-"))
        self.assertEqual(sched_data["status"], FollowUpSchedule.Status.PENDING)

        # Create a second pending schedule for tenant A (not converted) to verify conversion rate
        FollowUpSchedule.unscoped.create(
            tenant_id=self.tenant_a,
            patient=self.patient_a,
            rule=self.rule_a,
            scheduled_for=timezone.now() + timedelta(days=10),
            status=FollowUpSchedule.Status.PENDING,
        )

        # Public GET by token_code (no X-Tenant-ID required)
        res_pub_get = self.client.get(f"/api/public/followups/{token_code}/")
        self.assertEqual(res_pub_get.status_code, status.HTTP_200_OK)
        self.assertEqual(res_pub_get.json()["patient_name"], "سارا محمدی")
        self.assertFalse(res_pub_get.json()["converted"])

        # Public POST confirm -> creates ReturnConversion and publishes retention.conversion_recorded
        with self.captureOnCommitCallbacks(execute=True):
            res_confirm = self.client.post(
                f"/api/public/followups/{token_code}/confirm/",
                data={"revenue_amount": "525000.00", "notes": "رزرو وقت مجدد انجام شد"},
                format="json",
            )
        self.assertEqual(res_confirm.status_code, status.HTTP_201_CREATED)
        self.assertEqual(
            ReturnConversion.objects.for_tenant(self.tenant_a).count(), 1
        )
        schedule_obj = FollowUpSchedule.unscoped.get(token_code=token_code)
        self.assertEqual(schedule_obj.status, FollowUpSchedule.Status.CONVERTED)

        mock_publish.assert_called_once()
        pub_kwargs = mock_publish.call_args.kwargs
        self.assertEqual(pub_kwargs["event_type"], "retention.conversion_recorded")
        self.assertEqual(str(pub_kwargs["tenant_id"]), str(self.tenant_a))

        # Re-confirming the same token returns 409 Conflict
        res_dup = self.client.post(
            f"/api/public/followups/{token_code}/confirm/",
            data={"revenue_amount": "1000.00"},
            format="json",
        )
        self.assertEqual(res_dup.status_code, status.HTTP_409_CONFLICT)

        # ROI Analytics for Tenant A (1 converted out of 2 schedules = 50.0%, revenue=525000, cost=25000, net=500000, ROI=2000.0%)
        res_roi_a = self.client.get(
            "/api/analytics/roi/", **self._headers(self.tenant_a)
        )
        self.assertEqual(res_roi_a.status_code, status.HTTP_200_OK)
        roi = res_roi_a.json()
        self.assertEqual(roi["total_schedules"], 2)
        self.assertEqual(roi["converted_count"], 1)
        self.assertEqual(roi["conversion_rate_percent"], 50.0)
        self.assertEqual(roi["total_revenue"], "525000.00")
        self.assertEqual(roi["total_cost"], "25000.00")
        self.assertEqual(roi["net_profit"], "500000.00")
        self.assertEqual(roi["roi_percent"], 2000.0)

        # Tenant B ROI stays 0
        res_roi_b = self.client.get(
            "/api/analytics/roi/", **self._headers(self.tenant_b)
        )
        self.assertEqual(res_roi_b.status_code, status.HTTP_200_OK)
        self.assertEqual(res_roi_b.json()["total_schedules"], 0)
        self.assertEqual(res_roi_b.json()["converted_count"], 0)

        # Activity logs recorded for Tenant A
        res_logs = self.client.get(
            "/api/activity-logs/", **self._headers(self.tenant_a)
        )
        self.assertEqual(res_logs.status_code, status.HTTP_200_OK)
        actions = {row["action"] for row in res_logs.json()["results"]}
        self.assertIn("schedule.created_from_visit", actions)
        self.assertIn("retention.conversion_recorded", actions)
        self.assertEqual(ActivityLog.objects.for_tenant(self.tenant_b).count(), 0)
