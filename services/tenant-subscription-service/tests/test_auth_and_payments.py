"""Tests for dual authentication (OTP + Password), seed_admin, and payment simulation."""

from datetime import timedelta
from io import StringIO
from unittest.mock import patch
from django.core.management import call_command
from django.test import override_settings
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from apps.accounts.models import OTPCode, User
from apps.core.models import ActivityLog
from apps.subscriptions.models import PaymentTransaction, Subscription, SubscriptionPlan
from apps.tenants.models import Tenant


@override_settings(EVENT_PUBLISHER_ENABLED=True)
class DualAuthAndPaymentTests(APITestCase):
    def setUp(self):
        self.tenant = Tenant.objects.create(
            name="کلینیک تخصصی آریا",
            slug="aria-clinic",
            business_category="clinic",
            requires_prepayment=True,
            prepayment_amount="150000.00",
        )
        self.plan = SubscriptionPlan.objects.create(
            name="پلن حرفه‌ای",
            code="pro_monthly",
            monthly_price="2400000.00",
            message_quota=10000,
            max_users=10,
            max_customers=5000,
        )

    def test_otp_flow_auto_registers_customer_sets_password_and_logs_in(self):
        phone = "09123456789"

        # 1. Request fake OTP
        res_req = self.client.post(
            "/api/auth/otp/request/",
            data={"phone": phone},
            format="json",
        )
        self.assertEqual(res_req.status_code, status.HTTP_200_OK)
        debug_otp = res_req.json()["debug_otp"]
        self.assertEqual(len(debug_otp), 6)

        # Wrong OTP fails
        res_bad = self.client.post(
            "/api/auth/otp/verify/",
            data={"phone": phone, "code": "000000"},
            format="json",
        )
        self.assertEqual(res_bad.status_code, status.HTTP_400_BAD_REQUEST)

        # 2. Verify OTP -> auto-registers customer and issues JWT
        res_ver = self.client.post(
            "/api/auth/otp/verify/",
            data={"phone": phone, "code": debug_otp, "full_name": "سارا محمدی"},
            format="json",
        )
        self.assertEqual(res_ver.status_code, status.HTTP_200_OK)
        self.assertTrue(res_ver.json()["created"])
        token = res_ver.json()["access_token"]
        self.assertEqual(res_ver.json()["user"]["role"], User.Role.CUSTOMER)
        self.assertFalse(res_ver.json()["user"]["has_password"])

        # Re-using the same OTP fails
        res_reuse = self.client.post(
            "/api/auth/otp/verify/",
            data={"phone": phone, "code": debug_otp},
            format="json",
        )
        self.assertEqual(res_reuse.status_code, status.HTTP_400_BAD_REQUEST)

        # 3. Set password using Bearer JWT
        res_set_pw = self.client.post(
            "/api/auth/set-password/",
            data={"password": "StrongPassword123"},
            format="json",
            HTTP_AUTHORIZATION=f"Bearer {token}",
        )
        self.assertEqual(res_set_pw.status_code, status.HTTP_200_OK)
        self.assertTrue(res_set_pw.json()["user"]["has_password"])

        # 4. Password login succeeds
        res_login = self.client.post(
            "/api/auth/login/",
            data={"phone": phone, "password": "StrongPassword123"},
            format="json",
        )
        self.assertEqual(res_login.status_code, status.HTTP_200_OK)
        pw_token = res_login.json()["access_token"]

        # Wrong password fails
        res_bad_pw = self.client.post(
            "/api/auth/login/",
            data={"phone": phone, "password": "WrongPassword"},
            format="json",
        )
        self.assertEqual(res_bad_pw.status_code, status.HTTP_401_UNAUTHORIZED)

        # 5. GET /api/auth/me/ returns profile
        res_me = self.client.get(
            "/api/auth/me/",
            HTTP_AUTHORIZATION=f"Bearer {pw_token}",
        )
        self.assertEqual(res_me.status_code, status.HTTP_200_OK)
        self.assertEqual(res_me.json()["user"]["phone"], phone)
        self.assertEqual(res_me.json()["user"]["full_name"], "سارا محمدی")

    def test_expired_otp_is_rejected(self):
        otp = OTPCode.issue_for_phone("09129990000")
        OTPCode.objects.filter(id=otp.id).update(
            expires_at=timezone.now() - timedelta(minutes=1)
        )
        res = self.client.post(
            "/api/auth/otp/verify/",
            data={"phone": "09129990000", "code": otp.code},
            format="json",
        )
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)

    def test_seed_admin_command_creates_platform_admin_and_auth_me_includes_subscription(self):
        out = StringIO()
        call_command(
            "seed_admin",
            phone="09120001111",
            password="AdminSecret99",
            name="مدیر کل تست",
            stdout=out,
        )
        self.assertIn("platform_admin", out.getvalue())

        res_login = self.client.post(
            "/api/auth/login/",
            data={"phone": "09120001111", "password": "AdminSecret99"},
            format="json",
        )
        self.assertEqual(res_login.status_code, status.HTTP_200_OK)
        self.assertEqual(res_login.json()["user"]["role"], User.Role.PLATFORM_ADMIN)

        # Also test tenant_owner auth/me returns subscription status
        now = timezone.now()
        Subscription.unscoped.create(
            tenant_id=self.tenant.id,
            plan=self.plan,
            status=Subscription.Status.ACTIVE,
            starts_at=now,
            ends_at=now + timedelta(days=30),
        )
        owner = User.objects.create(
            phone="09128887766",
            full_name="مالک کلینیک",
            role=User.Role.TENANT_OWNER,
            tenant=self.tenant,
        )
        owner.set_password("OwnerPass123")
        owner.save()

        res_owner_login = self.client.post(
            "/api/auth/login/",
            data={"phone": "09128887766", "password": "OwnerPass123"},
            format="json",
        )
        owner_token = res_owner_login.json()["access_token"]
        res_me = self.client.get(
            "/api/auth/me/",
            HTTP_AUTHORIZATION=f"Bearer {owner_token}",
        )
        self.assertEqual(res_me.status_code, status.HTTP_200_OK)
        self.assertEqual(res_me.json()["user"]["tenant_id"], str(self.tenant.id))
        self.assertEqual(res_me.json()["subscription"]["status"], "active")

    @patch("apps.events.publisher.event_publisher.publish")
    def test_simulated_payment_activates_subscription_and_handles_failed_prepayment(
        self, mock_publish
    ):
        # 1. Failed subscription payment keeps trial/inactive state
        now = timezone.now()
        sub = Subscription.unscoped.create(
            tenant_id=self.tenant.id,
            plan=self.plan,
            status=Subscription.Status.TRIAL,
            starts_at=now,
            ends_at=now + timedelta(days=7),
        )

        with self.captureOnCommitCallbacks(execute=True):
            res_fail = self.client.post(
                "/api/payments/simulate/",
                data={
                    "transaction_type": "subscription",
                    "subscription_id": str(sub.id),
                    "status": "failed",
                    "amount": "2400000.00",
                },
                format="json",
                HTTP_X_TENANT_ID=str(self.tenant.id),
            )
        self.assertEqual(res_fail.status_code, status.HTTP_201_CREATED)
        self.assertEqual(res_fail.json()["transaction"]["status"], "failed")
        sub.refresh_from_db()
        self.assertEqual(sub.status, Subscription.Status.TRIAL)
        mock_publish.assert_not_called()

        # 2. Successful subscription payment activates subscription and publishes event
        with self.captureOnCommitCallbacks(execute=True):
            res_ok = self.client.post(
                "/api/payments/simulate/",
                data={
                    "transaction_type": "subscription",
                    "subscription_id": str(sub.id),
                    "status": "success",
                    "amount": "2400000.00",
                },
                format="json",
                HTTP_X_TENANT_ID=str(self.tenant.id),
            )
        self.assertEqual(res_ok.status_code, status.HTTP_201_CREATED)
        self.assertEqual(res_ok.json()["transaction"]["status"], "success")
        self.assertEqual(res_ok.json()["subscription"]["status"], "active")
        sub.refresh_from_db()
        self.assertEqual(sub.status, Subscription.Status.ACTIVE)

        mock_publish.assert_called_once()
        self.assertEqual(
            mock_publish.call_args.kwargs["event_type"], "subscription.activated"
        )

        # 3. Prepayment simulation
        res_pre = self.client.post(
            "/api/payments/simulate/",
            data={
                "tenant_id": str(self.tenant.id),
                "transaction_type": "appointment_prepayment",
                "status": "success",
                "amount": "150000.00",
                "reference_id": "appt-draft-1",
            },
            format="json",
        )
        self.assertEqual(res_pre.status_code, status.HTTP_201_CREATED)
        self.assertEqual(
            PaymentTransaction.objects.for_tenant(self.tenant.id).count(), 3
        )
        self.assertTrue(
            ActivityLog.objects.for_tenant(self.tenant.id)
            .filter(action="payment.success")
            .exists()
        )
