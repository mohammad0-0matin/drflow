"""Integration tests for DRF APIs, X-Tenant-ID enforcement, and subscription actions."""

from datetime import timedelta
import uuid
from django.test import override_settings
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from apps.core.models import ActivityLog
from apps.subscriptions.models import Subscription, SubscriptionPlan
from apps.tenants.models import Tenant, TenantUser


@override_settings(EVENT_PUBLISHER_ENABLED=False)
class TenantSubscriptionAPITests(APITestCase):
    def setUp(self):
        self.tenant_a = Tenant.objects.create(name="کلینیک آریا", slug="aria-clinic")
        self.tenant_b = Tenant.objects.create(name="کلینیک بهار", slug="bahar-clinic")
        self.inactive_tenant = Tenant.objects.create(
            name="کلینیک غیرفعال", slug="inactive-clinic", is_active=False
        )
        self.plan = SubscriptionPlan.objects.create(
            name="پلن حرفه‌ای",
            code="pro_monthly",
            monthly_price=1500000,
            message_quota=10000,
            max_users=2,
            max_customers=5000,
            features_json={"sms": True, "email": True},
        )
        now = timezone.now()
        self.sub_a = Subscription.unscoped.create(
            tenant_id=self.tenant_a.id,
            plan=self.plan,
            status=Subscription.Status.TRIAL,
            starts_at=now,
            ends_at=now + timedelta(days=14),
        )
        self.sub_b = Subscription.unscoped.create(
            tenant_id=self.tenant_b.id,
            plan=self.plan,
            status=Subscription.Status.ACTIVE,
            starts_at=now,
            ends_at=now + timedelta(days=30),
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
            self.assertEqual(res.json()["database"], "ok")
            self.assertEqual(res.json()["service"], "tenant-subscription-service")

    def test_missing_or_invalid_tenant_header_rejected(self):
        # Missing header on tenant-scoped endpoints
        for endpoint in ("/api/users/", "/api/subscriptions/", "/api/activity-logs/"):
            res = self.client.get(endpoint)
            self.assertEqual(res.status_code, status.HTTP_403_FORBIDDEN)

        # Malformed UUID in X-Tenant-ID
        res_bad = self.client.get("/api/users/", HTTP_X_TENANT_ID="not-a-uuid")
        self.assertEqual(res_bad.status_code, status.HTTP_400_BAD_REQUEST)

        # Unknown tenant UUID
        res_unknown = self.client.get("/api/users/", **self._headers(uuid.uuid4()))
        self.assertEqual(res_unknown.status_code, status.HTTP_403_FORBIDDEN)

        # Inactive tenant UUID
        res_inactive = self.client.get(
            "/api/users/", **self._headers(self.inactive_tenant.id)
        )
        self.assertEqual(res_inactive.status_code, status.HTTP_403_FORBIDDEN)

    def test_cross_tenant_user_isolation_and_quota(self):
        user_b = TenantUser.unscoped.create(
            tenant_id=self.tenant_b.id,
            full_name="کاربر ب",
            phone="09121111111",
            role=TenantUser.Role.MANAGER,
        )

        # Tenant A creates a user
        corr_id = uuid.uuid4()
        res_create = self.client.post(
            "/api/users/",
            data={
                "full_name": "سارا محمدی",
                "phone": "09122222222",
                "role": "admin",
            },
            format="json",
            **self._headers(self.tenant_a.id, corr_id),
        )
        self.assertEqual(res_create.status_code, status.HTTP_201_CREATED)
        self.assertEqual(res_create.headers.get("X-Correlation-ID"), str(corr_id))
        self.assertEqual(res_create.json()["tenant_id"], str(self.tenant_a.id))

        # Tenant A cannot pass Tenant B's tenant_id in payload
        res_mismatch = self.client.post(
            "/api/users/",
            data={
                "tenant_id": str(self.tenant_b.id),
                "full_name": "نفوذ",
                "phone": "09123333333",
            },
            format="json",
            **self._headers(self.tenant_a.id),
        )
        self.assertEqual(res_mismatch.status_code, status.HTTP_403_FORBIDDEN)

        # Tenant A list only sees its own users (not Tenant B's)
        res_list = self.client.get("/api/users/", **self._headers(self.tenant_a.id))
        self.assertEqual(res_list.status_code, status.HTTP_200_OK)
        self.assertEqual(res_list.json()["count"], 1)

        # Tenant A cannot retrieve/update/delete Tenant B's user
        res_get_b = self.client.get(
            f"/api/users/{user_b.id}/", **self._headers(self.tenant_a.id)
        )
        self.assertEqual(res_get_b.status_code, status.HTTP_404_NOT_FOUND)

        # max_users=2 quota enforcement for Tenant A (already has 1 user)
        res_second = self.client.post(
            "/api/users/",
            data={"full_name": "کاربر دوم", "email": "u2@aria.ir", "role": "staff"},
            format="json",
            **self._headers(self.tenant_a.id),
        )
        self.assertEqual(res_second.status_code, status.HTTP_201_CREATED)

        res_third = self.client.post(
            "/api/users/",
            data={"full_name": "کاربر سوم", "email": "u3@aria.ir", "role": "viewer"},
            format="json",
            **self._headers(self.tenant_a.id),
        )
        self.assertEqual(res_third.status_code, status.HTTP_400_BAD_REQUEST)

    def test_subscription_activate_suspend_and_cross_tenant_isolation(self):
        # Cross-tenant retrieval of Tenant B's subscription must fail with 404
        res_cross = self.client.post(
            f"/api/subscriptions/{self.sub_b.id}/suspend/",
            data={},
            format="json",
            **self._headers(self.tenant_a.id),
        )
        self.assertEqual(res_cross.status_code, status.HTTP_404_NOT_FOUND)

        # Activate Tenant A subscription
        res_act = self.client.post(
            f"/api/subscriptions/{self.sub_a.id}/activate/",
            data={"duration_days": 30},
            format="json",
            **self._headers(self.tenant_a.id),
        )
        self.assertEqual(res_act.status_code, status.HTTP_200_OK)
        self.assertEqual(res_act.json()["status"], Subscription.Status.ACTIVE)

        # Current subscription endpoint
        res_curr = self.client.get(
            "/api/subscriptions/current/", **self._headers(self.tenant_a.id)
        )
        self.assertEqual(res_curr.status_code, status.HTTP_200_OK)
        self.assertEqual(res_curr.json()["id"], str(self.sub_a.id))

        # Suspend Tenant A subscription
        res_susp = self.client.post(
            f"/api/subscriptions/{self.sub_a.id}/suspend/",
            data={"reason": "payment_overdue"},
            format="json",
            **self._headers(self.tenant_a.id),
        )
        self.assertEqual(res_susp.status_code, status.HTTP_200_OK)
        self.assertEqual(res_susp.json()["status"], Subscription.Status.SUSPENDED)

        # Verify activity logs recorded for Tenant A only
        res_logs = self.client.get(
            "/api/activity-logs/", **self._headers(self.tenant_a.id)
        )
        self.assertEqual(res_logs.status_code, status.HTTP_200_OK)
        actions = {item["action"] for item in res_logs.json()["results"]}
        self.assertIn("subscription.activated", actions)
        self.assertIn("subscription.suspended", actions)
        self.assertEqual(
            ActivityLog.objects.for_tenant(self.tenant_b.id).count(), 0
        )
