"""Tests for unified authentication (OTP + Password), seed_admin, self-service tenant creation, and payment simulation."""

from datetime import timedelta
from io import StringIO
from unittest.mock import patch
from django.core.management import call_command
from django.test import override_settings
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from apps.accounts.jwt_utils import decode_access_token, issue_access_token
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

    def test_otp_flow_auto_registers_unified_user_sets_password_and_logs_in(self):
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

        # 2. Verify OTP -> auto-registers unified user (is_platform_admin=False, tenant_id=None) and issues JWT
        res_ver = self.client.post(
            "/api/auth/otp/verify/",
            data={"phone": phone, "code": debug_otp, "full_name": "سارا محمدی"},
            format="json",
        )
        self.assertEqual(res_ver.status_code, status.HTTP_200_OK)
        self.assertTrue(res_ver.json()["created"])
        token = res_ver.json()["access_token"]
        user_payload = res_ver.json()["user"]
        self.assertNotIn("role", user_payload)
        self.assertFalse(user_payload["is_platform_admin"])
        self.assertIsNone(user_payload["tenant_id"])
        self.assertFalse(user_payload["has_password"])

        claims = decode_access_token(token)
        self.assertFalse(claims["is_platform_admin"])
        self.assertIsNone(claims["tenant_id"])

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

        # 5. GET /api/auth/me/ returns unified fields
        res_me = self.client.get(
            "/api/auth/me/",
            HTTP_AUTHORIZATION=f"Bearer {pw_token}",
        )
        self.assertEqual(res_me.status_code, status.HTTP_200_OK)
        self.assertEqual(res_me.json()["user"]["phone"], phone)
        self.assertEqual(res_me.json()["user"]["full_name"], "سارا محمدی")
        self.assertFalse(res_me.json()["is_platform_admin"])
        self.assertIsNone(res_me.json()["tenant_id"])

        # 6. PATCH /api/auth/me/ updates full_name and password
        res_patch_me = self.client.patch(
            "/api/auth/me/",
            data={"full_name": "سارا رضایی", "password": "UpdatedPass99"},
            format="json",
            HTTP_AUTHORIZATION=f"Bearer {pw_token}",
        )
        self.assertEqual(res_patch_me.status_code, status.HTTP_200_OK)
        self.assertEqual(res_patch_me.json()["user"]["full_name"], "سارا رضایی")
        self.assertTrue(res_patch_me.json()["user"]["has_password"])

        res_relogin = self.client.post(
            "/api/auth/login/",
            data={"phone": phone, "password": "UpdatedPass99"},
            format="json",
        )
        self.assertEqual(res_relogin.status_code, status.HTTP_200_OK)

    def test_authenticated_user_creates_clinic_receives_new_jwt_and_reads_tenants_my(self):
        # Register regular user via OTP
        otp_req = self.client.post(
            "/api/auth/otp/request/", data={"phone": "09127771122"}, format="json"
        )
        otp_ver = self.client.post(
            "/api/auth/otp/verify/",
            data={
                "phone": "09127771122",
                "code": otp_req.json()["debug_otp"],
                "full_name": "دکتر راد",
            },
            format="json",
        )
        initial_token = otp_ver.json()["access_token"]

        # Before creating a clinic, /api/tenants/my/ returns empty list (count=0)
        res_my_empty = self.client.get(
            "/api/tenants/my/",
            HTTP_AUTHORIZATION=f"Bearer {initial_token}",
        )
        self.assertEqual(res_my_empty.status_code, status.HTTP_200_OK)
        self.assertEqual(res_my_empty.json()["count"], 0)
        self.assertEqual(res_my_empty.json()["results"], [])

        # User creates clinic 1 via POST /api/tenants/ -> links owner and returns fresh JWT
        res_create = self.client.post(
            "/api/tenants/",
            data={
                "name": "کلینیک لبخند نو",
                "slug": "new-smile-clinic",
                "business_category": "dental",
                "requires_prepayment": True,
                "prepayment_amount": "200000.00",
            },
            format="json",
            HTTP_AUTHORIZATION=f"Bearer {initial_token}",
        )
        self.assertEqual(res_create.status_code, status.HTTP_201_CREATED)
        body = res_create.json()
        clinic_id = body["id"]
        new_token = body["access_token"]
        self.assertTrue(new_token)

        new_claims = decode_access_token(new_token)
        self.assertEqual(new_claims["tenant_id"], clinic_id)
        self.assertIn(clinic_id, new_claims["tenant_ids"])
        self.assertFalse(new_claims["is_platform_admin"])

        # GET /api/tenants/my/ now returns the user's clinic in results
        res_my = self.client.get(
            "/api/tenants/my/",
            HTTP_AUTHORIZATION=f"Bearer {new_token}",
        )
        self.assertEqual(res_my.status_code, status.HTTP_200_OK)
        self.assertEqual(res_my.json()["count"], 1)
        self.assertEqual(res_my.json()["results"][0]["id"], clinic_id)
        self.assertEqual(res_my.json()["results"][0]["name"], "کلینیک لبخند نو")

        # User can create a second clinic (1 user -> N clinics)
        res_create_2 = self.client.post(
            "/api/tenants/",
            data={
                "name": "کلینیک پوست مهر",
                "slug": "mehr-skin-clinic",
                "business_category": "beauty",
            },
            format="json",
            HTTP_AUTHORIZATION=f"Bearer {new_token}",
        )
        self.assertEqual(res_create_2.status_code, status.HTTP_201_CREATED)
        clinic_2_id = res_create_2.json()["id"]
        claims_2 = decode_access_token(res_create_2.json()["access_token"])
        self.assertIn(clinic_id, claims_2["tenant_ids"])
        self.assertIn(clinic_2_id, claims_2["tenant_ids"])

        res_my_2 = self.client.get(
            "/api/tenants/my/",
            HTTP_AUTHORIZATION=f"Bearer {res_create_2.json()['access_token']}",
        )
        self.assertEqual(res_my_2.status_code, status.HTTP_200_OK)
        self.assertEqual(res_my_2.json()["count"], 2)

        # PATCH /api/tenants/my/ updates prepayment settings and publishes tenant.updated
        with patch("apps.tenants.views.publish_event") as mock_pub:
            with self.captureOnCommitCallbacks(execute=True):
                res_patch = self.client.patch(
                    f"/api/tenants/my/?tenant_id={clinic_2_id}",
                    data={"requires_prepayment": True, "prepayment_amount": "150000.00"},
                    format="json",
                    HTTP_AUTHORIZATION=f"Bearer {res_create_2.json()['access_token']}",
                )
            self.assertEqual(res_patch.status_code, status.HTTP_200_OK)
            self.assertTrue(res_patch.json()["requires_prepayment"])
            self.assertEqual(mock_pub.call_count, 1)
            self.assertEqual(mock_pub.call_args.kwargs["event_type"], "tenant.updated")

    def test_plans_endpoint_auto_seeds_default_plans_when_empty(self):
        SubscriptionPlan.objects.all().delete()
        self.assertEqual(SubscriptionPlan.objects.count(), 0)
        res = self.client.get("/api/plans/")
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        data = res.json()
        items = data.get("results", data)
        self.assertGreaterEqual(len(items), 2)
        self.assertEqual(SubscriptionPlan.objects.count(), 2)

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

    def test_seed_admin_command_sets_is_platform_admin_and_auth_me_includes_subscription(self):
        out = StringIO()
        call_command(
            "seed_admin",
            phone="09120001111",
            password="AdminSecret99",
            name="مدیر کل تست",
            stdout=out,
        )
        self.assertIn("is_platform_admin=True", out.getvalue())

        res_login = self.client.post(
            "/api/auth/login/",
            data={"phone": "09120001111", "password": "AdminSecret99"},
            format="json",
        )
        self.assertEqual(res_login.status_code, status.HTTP_200_OK)
        self.assertTrue(res_login.json()["user"]["is_platform_admin"])

        # Also test user with attached tenant gets subscription status in /api/auth/me/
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
            is_platform_admin=False,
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
        self.assertFalse(res_me.json()["is_platform_admin"])
        self.assertEqual(res_me.json()["tenant_id"], str(self.tenant.id))
        self.assertEqual(res_me.json()["user"]["tenant_id"], str(self.tenant.id))
        self.assertEqual(res_me.json()["subscription"]["status"], "active")

    @patch("apps.events.publisher.event_publisher.publish")
    def test_simulated_payment_activates_subscription_and_handles_failed_prepayment(
        self, mock_publish
    ):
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

    @patch("apps.subscriptions.views.publish_event")
    def test_renewing_active_subscription_accumulates_quota_and_extends_expiry(
        self, mock_publish
    ):
        Subscription.unscoped.filter(tenant_id=self.tenant.id).delete()
        # 1. Purchase initial plan (message_quota = 5000, duration = 30 days)
        with self.captureOnCommitCallbacks(execute=True):
            res_first = self.client.post(
                "/api/payments/simulate/",
                data={
                    "tenant_id": str(self.tenant.id),
                    "transaction_type": "subscription",
                    "plan_id": str(self.plan.id),
                    "status": "success",
                    "amount": "2400000.00",
                    "duration_days": 30,
                },
                format="json",
            )
        self.assertEqual(res_first.status_code, status.HTTP_201_CREATED)
        first_sub = res_first.json()["subscription"]
        first_sub_id = first_sub["id"]
        self.assertEqual(first_sub["remaining_quota"], 10000)

        # Simulate 100 SMS used
        sub_obj = Subscription.unscoped.get(id=first_sub_id)
        sub_obj.used_quota = 100
        sub_obj.save(update_fields=["used_quota"])
        first_ends_at = sub_obj.ends_at

        # 2. Renew with an upgraded plan (message_quota = 10000, duration = 30 days)
        pro_plus = SubscriptionPlan.objects.create(
            name="پلن ویژه",
            code="vip_monthly",
            monthly_price=4900000,
            message_quota=10000,
            max_users=25,
            max_customers=10000,
        )
        with self.captureOnCommitCallbacks(execute=True):
            res_renew = self.client.post(
                "/api/payments/simulate/",
                data={
                    "tenant_id": str(self.tenant.id),
                    "transaction_type": "subscription",
                    "plan_id": str(pro_plus.id),
                    "status": "success",
                    "amount": "4900000.00",
                    "duration_days": 30,
                },
                format="json",
            )
        self.assertEqual(res_renew.status_code, status.HTTP_201_CREATED)
        renewed_sub = res_renew.json()["subscription"]

        # Same subscription row updated (no duplicate), plan upgraded, quota accumulated (9900 + 10000 = 19900), ends_at extended by ~30 days
        self.assertEqual(renewed_sub["id"], first_sub_id)
        self.assertEqual(renewed_sub["plan_detail"]["code"], "vip_monthly")
        self.assertEqual(renewed_sub["remaining_quota"], 19900)
        self.assertEqual(renewed_sub["total_quota"], 20000)
        sub_obj.refresh_from_db()
        self.assertGreater(sub_obj.ends_at, first_ends_at + timedelta(days=29))
        self.assertEqual(mock_publish.call_count, 2)

    @patch("apps.events.publisher.event_publisher.publish")
    def test_platform_admin_can_create_tenant_for_owner_phone(self, mock_publish):
        admin_user = User.objects.create(
            phone="09120000001",
            full_name="مدیر کل",
            is_platform_admin=True,
        )
        admin_token = issue_access_token(admin_user)

        with self.captureOnCommitCallbacks(execute=True):
            res = self.client.post(
                "/api/tenants/",
                data={
                    "name": "کلینیک assigned",
                    "slug": "assigned-clinic",
                    "business_category": "clinic",
                    "owner_phone": "09127776655",
                },
                format="json",
                HTTP_AUTHORIZATION=f"Bearer {admin_token}",
            )
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        self.assertEqual(res.json()["owner_phone"], "09127776655")

        target_owner = User.objects.get(phone="09127776655")
        self.assertFalse(target_owner.is_platform_admin)
        self.assertEqual(str(target_owner.tenant_id), res.json()["id"])

        owner_token = issue_access_token(target_owner)
        my_res = self.client.get(
            "/api/tenants/my/",
            HTTP_AUTHORIZATION=f"Bearer {owner_token}",
        )
        self.assertEqual(my_res.status_code, status.HTTP_200_OK)
        self.assertEqual(my_res.json()["count"], 1)
        self.assertEqual(my_res.json()["results"][0]["id"], res.json()["id"])

