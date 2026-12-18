"""Tests for BroadcastCampaign audience preview, event publishing, idempotency, and discount booking."""

import uuid
from datetime import timedelta
from decimal import Decimal
from unittest.mock import patch

from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from apps.core.models import ActivityLog, TenantSnapshot
from apps.retention.models import Appointment, BroadcastCampaign, Patient, Service


class BroadcastCampaignTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.tenant_id = uuid.uuid4()
        self.other_tenant_id = uuid.uuid4()

        TenantSnapshot.objects.create(
            tenant_id=self.tenant_id,
            tenant_name="کلینیک آریا",
            slug="aria-clinic",
            business_category="clinic",
            requires_prepayment=False,
            prepayment_amount=Decimal("0"),
            is_active=True,
            subscription_status="active",
        )
        TenantSnapshot.objects.create(
            tenant_id=self.other_tenant_id,
            tenant_name="کلینیک دیگر",
            slug="other-clinic",
            business_category="clinic",
            requires_prepayment=False,
            prepayment_amount=Decimal("0"),
            is_active=True,
            subscription_status="active",
        )

        self.headers = {"HTTP_X_TENANT_ID": str(self.tenant_id)}
        self.other_headers = {"HTTP_X_TENANT_ID": str(self.other_tenant_id)}

        self.patient_active_1 = Patient.objects.create(
            tenant_id=self.tenant_id,
            full_name="سارا محمدی",
            phone="09121111111",
            opted_out=False,
        )
        self.patient_active_2 = Patient.objects.create(
            tenant_id=self.tenant_id,
            full_name="علی رضایی",
            phone="09122222222",
            opted_out=False,
        )
        self.patient_opted_out = Patient.objects.create(
            tenant_id=self.tenant_id,
            full_name="مریم کریمی",
            phone="09123333333",
            opted_out=True,
        )
        Patient.objects.create(
            tenant_id=self.other_tenant_id,
            full_name="بیمار کلینیک دیگر",
            phone="09124444444",
            opted_out=False,
        )

        self.service = Service.objects.create(
            tenant_id=self.tenant_id,
            title="ویزیت تخصصی",
            duration_minutes=30,
            price=Decimal("500000"),
            default_followup_days=30,
            is_active=True,
        )

    def test_audience_preview_and_recent_campaign_warning(self):
        resp = self.client.get("/api/campaigns/audience-preview/", **self.headers)
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data["total_customers"], 3)
        self.assertEqual(data["active_customers"], 2)
        self.assertEqual(data["opted_out_customers"], 1)
        self.assertFalse(data["recent_campaign_warning"])
        self.assertIsNone(data["last_campaign_sent_at"])

        BroadcastCampaign.objects.create(
            tenant_id=self.tenant_id,
            title="کمپین اخیر",
            discount_percent=15,
            discount_code="RECENT15",
            message_template="تخفیف ۱۵٪",
            expires_at=timezone.now() + timedelta(days=3),
            status=BroadcastCampaign.Status.SENT,
            target_count=2,
            excluded_opted_out_count=1,
            sent_at=timezone.now() - timedelta(days=2),
        )

        resp2 = self.client.get("/api/campaigns/audience-preview/", **self.headers)
        self.assertEqual(resp2.status_code, 200)
        data2 = resp2.json()
        self.assertTrue(data2["recent_campaign_warning"])
        self.assertIsNotNone(data2["last_campaign_sent_at"])

    @patch("apps.retention.services.publish_event")
    def test_create_campaign_publishes_only_to_active_patients_with_deterministic_event_id(
        self, mock_publish
    ):
        with self.captureOnCommitCallbacks(execute=True):
            resp = self.client.post(
                "/api/campaigns/",
                {
                    "title": "تخفیف ویژه آخر هفته",
                    "discount_percent": 20,
                    "discount_code": "flash20",
                    "duration_days": 5,
                    "message_template": "سلام {patient_name} عزیز، {discount_percent}% تخفیف با کد {discount_code}",
                },
                format="json",
                **self.headers,
            )

        self.assertEqual(resp.status_code, 201)
        data = resp.json()
        self.assertEqual(data["discount_code"], "FLASH20")
        self.assertEqual(data["target_count"], 2)
        self.assertEqual(data["excluded_opted_out_count"], 1)
        self.assertEqual(data["status"], BroadcastCampaign.Status.SENT)

        self.assertEqual(mock_publish.call_count, 2)
        published_event_ids = set()
        published_phones = set()
        for call in mock_publish.call_args_list:
            kwargs = call.kwargs
            self.assertEqual(kwargs["event_type"], "campaign.broadcast_due")
            self.assertEqual(kwargs["tenant_id"], self.tenant_id)
            self.assertIsNotNone(kwargs["event_id"])
            published_event_ids.add(str(kwargs["event_id"]))
            published_phones.add(kwargs["payload"]["recipient_phone"])
            self.assertEqual(kwargs["payload"]["discount_code"], "FLASH20")

        self.assertEqual(len(published_event_ids), 2)
        self.assertEqual(published_phones, {"09121111111", "09122222222"})
        self.assertNotIn("09123333333", published_phones)

        expected_id_1 = str(
            uuid.uuid5(
                uuid.NAMESPACE_URL,
                f"campaign:{data['id']}:patient:{self.patient_active_1.id}",
            )
        )
        self.assertIn(expected_id_1, published_event_ids)

        self.assertTrue(
            ActivityLog.objects.for_tenant(self.tenant_id)
            .filter(action="campaign.broadcast_sent")
            .exists()
        )

        # Ensure other tenant cannot see this campaign
        other_list = self.client.get("/api/campaigns/", **self.other_headers)
        self.assertEqual(other_list.status_code, 200)
        self.assertEqual(other_list.json()["count"], 0)

    @patch("apps.retention.services.publish_event")
    def test_booking_with_discount_code_increments_campaign_bookings_count(
        self, mock_publish
    ):
        with self.captureOnCommitCallbacks(execute=True):
            camp_resp = self.client.post(
                "/api/campaigns/",
                {
                    "title": "کمپین بهاره",
                    "discount_percent": 25,
                    "discount_code": "SPRING25",
                    "duration_days": 7,
                    "message_template": "کد {discount_code}",
                },
                format="json",
                **self.headers,
            )
        self.assertEqual(camp_resp.status_code, 201)

        book_resp = self.client.post(
            "/api/appointments/book/",
            {
                "tenant_id": str(self.tenant_id),
                "service_id": str(self.service.id),
                "patient_name": "سارا محمدی",
                "patient_phone": "09121111111",
                "scheduled_at": (timezone.now() + timedelta(days=2)).isoformat(),
                "discount_code": "spring25",
            },
            format="json",
        )
        self.assertEqual(book_resp.status_code, 201)
        self.assertEqual(book_resp.json()["discount_code"], "SPRING25")

        appt = Appointment.objects.get(id=book_resp.json()["id"])
        self.assertEqual(appt.discount_code, "SPRING25")

        list_resp = self.client.get("/api/campaigns/", **self.headers)
        self.assertEqual(list_resp.status_code, 200)
        results = list_resp.json()["results"]
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]["bookings_count"], 1)
