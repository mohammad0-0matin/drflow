"""Tests for Service, Appointment booking with prepayment, and no_show -> discount -> dropped flow."""

import uuid
from datetime import timedelta
from decimal import Decimal
from unittest.mock import patch

from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from apps.core.models import ActivityLog, TenantSnapshot
from apps.retention.models import Appointment, FollowUpSchedule, Service


class AppointmentAndNoShowFlowTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.tenant_id = uuid.uuid4()
        self.other_tenant_id = uuid.uuid4()

        TenantSnapshot.objects.create(
            tenant_id=self.tenant_id,
            tenant_name="کلینیک آزمایشی بهار",
            slug="bahar-clinic",
            business_category="clinic",
            requires_prepayment=True,
            prepayment_amount=Decimal("250000"),
            is_active=True,
            subscription_status="active",
        )
        TenantSnapshot.objects.create(
            tenant_id=self.other_tenant_id,
            tenant_name="کلینیک دوم",
            slug="second-clinic",
            business_category="clinic",
            requires_prepayment=False,
            prepayment_amount=Decimal("0"),
            is_active=True,
            subscription_status="active",
        )

        self.headers = {"HTTP_X_TENANT_ID": str(self.tenant_id)}
        self.other_headers = {"HTTP_X_TENANT_ID": str(self.other_tenant_id)}

    def test_service_crud_and_public_tenant_directory(self):
        # Create service under tenant A
        resp = self.client.post(
            "/api/services/",
            {
                "title": "جرم‌گیری و بروساژ",
                "duration_minutes": 45,
                "price": "1800000",
                "default_followup_days": 180,
                "is_active": True,
            },
            format="json",
            **self.headers,
        )
        self.assertEqual(resp.status_code, 201, resp.content)
        service_id = resp.json()["id"]

        # Tenant B cannot see Tenant A's service
        other_list = self.client.get("/api/services/", **self.other_headers)
        self.assertEqual(other_list.status_code, 200)
        self.assertEqual(other_list.json()["count"], 0)
        self.assertEqual(len(other_list.json()["results"]), 0)

        # Public tenants endpoint returns active tenants with prepayment info
        pub_tenants = self.client.get("/api/public/tenants/")
        self.assertEqual(pub_tenants.status_code, 200)
        self.assertEqual(pub_tenants.json()["count"], 2)

        # Public tenant services lists active services for tenant A
        pub_services = self.client.get(
            f"/api/public/tenants/{self.tenant_id}/services/"
        )
        self.assertEqual(pub_services.status_code, 200)
        self.assertEqual(pub_services.json()["count"], 1)
        self.assertEqual(pub_services.json()["results"][0]["id"], service_id)

    def test_booking_prepayment_enforcement_and_my_appointments(self):
        service = Service.unscoped.create(
            tenant_id=self.tenant_id,
            title="چکاپ تخصصی پوست",
            duration_minutes=30,
            price=Decimal("1200000"),
            default_followup_days=90,
            is_active=True,
        )
        scheduled_at = (timezone.now() + timedelta(days=2)).isoformat()

        # Unpaid booking is rejected with 402 Payment Required
        fail_resp = self.client.post(
            "/api/appointments/book/",
            {
                "tenant_id": str(self.tenant_id),
                "service_id": str(service.id),
                "patient_phone": "09120001122",
                "patient_name": "مریم کریمی",
                "scheduled_at": scheduled_at,
                "prepayment_paid": False,
            },
            format="json",
        )
        self.assertEqual(fail_resp.status_code, 402, fail_resp.content)

        # Paid booking succeeds with 201 Created and sets prepayment_amount from TenantSnapshot
        ok_resp = self.client.post(
            "/api/appointments/book/",
            {
                "tenant_id": str(self.tenant_id),
                "service_id": str(service.id),
                "patient_phone": "09120001122",
                "patient_name": "مریم کریمی",
                "scheduled_at": scheduled_at,
                "prepayment_paid": True,
                "payment_ref": "PAY-98765",
            },
            format="json",
            HTTP_X_USER_PHONE="09120001122",
        )
        self.assertEqual(ok_resp.status_code, 201, ok_resp.content)
        self.assertTrue(ok_resp.json()["prepayment_paid"])
        self.assertEqual(Decimal(ok_resp.json()["prepayment_amount"]), Decimal("250000"))

        # Customer views their appointments using verified phone header
        my_resp = self.client.get(
            "/api/appointments/my/",
            HTTP_X_USER_PHONE="09120001122",
        )
        self.assertEqual(my_resp.status_code, 200)
        self.assertEqual(my_resp.json()["count"], 1)
        self.assertEqual(my_resp.json()["results"][0]["service_title"], "چکاپ تخصصی پوست")

    def test_completed_appointment_creates_default_followup_schedule(self):
        service = Service.unscoped.create(
            tenant_id=self.tenant_id,
            title="ایمپلنت",
            duration_minutes=60,
            price=Decimal("8000000"),
            default_followup_days=45,
            is_active=True,
        )
        appt = Appointment.unscoped.create(
            tenant_id=self.tenant_id,
            patient_phone="09123334455",
            patient_name="سعید ناصری",
            service=service,
            scheduled_at=timezone.now(),
            prepayment_paid=True,
            prepayment_amount=Decimal("250000"),
        )

        resp = self.client.post(
            f"/api/appointments/{appt.id}/status/",
            {"status": "completed"},
            format="json",
            **self.headers,
        )
        self.assertEqual(resp.status_code, 200, resp.content)
        data = resp.json()
        self.assertEqual(data["appointment"]["status"], "completed")
        self.assertIsNotNone(data["followup_schedule"])
        self.assertEqual(data["followup_schedule"]["status"], "pending")

        schedule = FollowUpSchedule.unscoped.get(id=data["followup_schedule"]["id"])
        delta_days = (schedule.scheduled_for - schedule.visit_date).days
        self.assertEqual(delta_days, 45)

    def test_no_show_recovery_discount_event_and_auto_drop(self):
        service = Service.unscoped.create(
            tenant_id=self.tenant_id,
            title="لیزر درمانی",
            duration_minutes=30,
            price=Decimal("2000000"),
            default_followup_days=30,
            is_active=True,
        )
        appt = Appointment.unscoped.create(
            tenant_id=self.tenant_id,
            patient_phone="09127778899",
            patient_name="الهام راد",
            service=service,
            scheduled_at=timezone.now(),
            prepayment_paid=True,
            prepayment_amount=Decimal("250000"),
        )

        with patch("apps.retention.services.publish_event") as mock_publish, self.captureOnCommitCallbacks(execute=True):
            no_show_resp = self.client.post(
                f"/api/appointments/{appt.id}/status/",
                {"status": "no_show", "no_show_expire_days": 5},
                format="json",
                **self.headers,
            )

        self.assertEqual(no_show_resp.status_code, 200, no_show_resp.content)
        body = no_show_resp.json()
        self.assertEqual(body["appointment"]["status"], "no_show")
        recovery_data = body["followup_schedule"]
        self.assertIsNotNone(recovery_data)
        self.assertEqual(recovery_data["status"], "queued")
        self.assertTrue(recovery_data["discount_code"].startswith("COMEBACK-"))
        self.assertTrue(recovery_data["is_no_show_recovery"])

        # Verify retention.reminder_due was published via transaction.on_commit
        mock_publish.assert_called_once()
        self.assertEqual(mock_publish.call_args.kwargs["event_type"], "retention.reminder_due")

        # Simulate expiry passing and run process-due -> auto-drops schedule
        schedule = FollowUpSchedule.unscoped.get(id=recovery_data["id"])
        schedule.expires_at = timezone.now() - timedelta(hours=1)
        schedule.save(update_fields=["expires_at"])

        with patch("apps.retention.services.publish_event") as mock_publish_after_drop, self.captureOnCommitCallbacks(execute=True):
            process_resp = self.client.post(
                "/api/schedules/process-due/",
                {},
                format="json",
                **self.headers,
            )

        self.assertEqual(process_resp.status_code, 200, process_resp.content)
        self.assertEqual(process_resp.json()["dropped_count"], 1)
        self.assertEqual(process_resp.json()["queued_count"], 0)
        mock_publish_after_drop.assert_not_called()

        schedule.refresh_from_db()
        self.assertEqual(schedule.status, FollowUpSchedule.Status.DROPPED)
        self.assertTrue(
            ActivityLog.unscoped.filter(
                tenant_id=self.tenant_id,
                action="schedule.auto_dropped",
            ).exists()
        )

    def test_explicit_mark_dropped_stops_further_confirmation(self):
        service = Service.unscoped.create(
            tenant_id=self.tenant_id,
            title="مشاوره تغذیه",
            duration_minutes=20,
            price=Decimal("500000"),
            default_followup_days=14,
            is_active=True,
        )
        appt = Appointment.unscoped.create(
            tenant_id=self.tenant_id,
            patient_phone="09128889900",
            patient_name="حسین رضایی",
            service=service,
            scheduled_at=timezone.now(),
            prepayment_paid=True,
            prepayment_amount=Decimal("250000"),
        )
        with patch("apps.retention.services.publish_event"), self.captureOnCommitCallbacks(execute=True):
            resp = self.client.post(
                f"/api/appointments/{appt.id}/status/",
                {"status": "no_show"},
                format="json",
                **self.headers,
            )
        schedule_id = resp.json()["followup_schedule"]["id"]
        token_code = resp.json()["followup_schedule"]["token_code"]

        drop_resp = self.client.post(
            f"/api/schedules/{schedule_id}/mark-dropped/",
            {},
            format="json",
            **self.headers,
        )
        self.assertEqual(drop_resp.status_code, 200, drop_resp.content)
        self.assertEqual(drop_resp.json()["status"], "dropped")

        # Dropped follow-up cannot be confirmed
        confirm_resp = self.client.post(
            f"/api/public/followups/{token_code}/confirm/",
            {"revenue_amount": "500000"},
            format="json",
        )
        self.assertEqual(confirm_resp.status_code, 400)

    def test_manual_admin_appointment_creation_and_weekly_date_filter(self):
        service = Service.unscoped.create(
            tenant_id=self.tenant_id,
            title="ویزیت حضوری",
            duration_minutes=30,
            price=Decimal("400000"),
            default_followup_days=30,
            is_active=True,
        )
        now = timezone.now()
        in_week = (now + timedelta(days=1)).isoformat()
        next_month = (now + timedelta(days=30)).isoformat()

        # Admin can manually create appointment even on prepayment-required tenant without prepayment_paid
        res1 = self.client.post(
            "/api/appointments/",
            {
                "service_id": str(service.id),
                "patient_phone": "09121112233",
                "patient_name": "مراجع حضوری",
                "scheduled_at": in_week,
                "prepayment_paid": False,
                "notes": "ثبت دستی منشی",
            },
            format="json",
            **self.headers,
        )
        self.assertEqual(res1.status_code, 201, res1.content)
        self.assertEqual(res1.json()["status"], "booked")

        res2 = self.client.post(
            "/api/appointments/",
            {
                "service_id": str(service.id),
                "patient_phone": "09124445566",
                "patient_name": "مراجع ماه بعد",
                "scheduled_at": next_month,
            },
            format="json",
            **self.headers,
        )
        self.assertEqual(res2.status_code, 201, res2.content)

        # Weekly date filter returns only the appointment within the 7-day range
        start_q = now.isoformat()
        end_q = (now + timedelta(days=7)).isoformat()
        list_res = self.client.get(
            "/api/appointments/",
            {"start_date": start_q, "end_date": end_q},
            **self.headers,
        )
        self.assertEqual(list_res.status_code, 200)
        self.assertEqual(list_res.json()["count"], 1)
        self.assertEqual(list_res.json()["results"][0]["patient_name"], "مراجع حضوری")

    def test_confirm_without_revenue_auto_uses_last_service_price(self):
        service = Service.unscoped.create(
            tenant_id=self.tenant_id,
            title="ایمپلنت",
            duration_minutes=60,
            price=Decimal("4500000.00"),
            default_followup_days=30,
            is_active=True,
        )
        appt = Appointment.unscoped.create(
            tenant_id=self.tenant_id,
            patient_phone="09127771234",
            patient_name="نگار احمدی",
            service=service,
            scheduled_at=timezone.now(),
            prepayment_paid=True,
            prepayment_amount=Decimal("250000"),
        )
        with patch("apps.retention.services.publish_event"), self.captureOnCommitCallbacks(execute=True):
            status_resp = self.client.post(
                f"/api/appointments/{appt.id}/status/",
                {"status": "no_show"},
                format="json",
                **self.headers,
            )
        self.assertEqual(status_resp.status_code, 200)
        token_code = status_resp.json()["followup_schedule"]["token_code"]

        # Patient confirms without sending revenue_amount -> backend derives 4,500,000 from service price
        with patch("apps.retention.services.publish_event"), self.captureOnCommitCallbacks(execute=True):
            confirm_resp = self.client.post(
                f"/api/public/followups/{token_code}/confirm/",
                {"notes": "فردا ساعت ۱۰ میام"},
                format="json",
            )
        self.assertEqual(confirm_resp.status_code, 201, confirm_resp.content)
        self.assertEqual(
            Decimal(confirm_resp.json()["conversion"]["revenue_amount"]),
            Decimal("4500000.00"),
        )
