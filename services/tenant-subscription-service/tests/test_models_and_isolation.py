"""Unit tests for domain models, constraints, and multi-tenant isolation."""

from datetime import timedelta
import uuid
from django.core.exceptions import ValidationError
from django.db import IntegrityError
from django.test import TestCase
from django.utils import timezone

from apps.core.context import reset_current_tenant_id, set_current_tenant_id
from apps.core.models import ActivityLog, record_activity
from apps.subscriptions.models import Subscription, SubscriptionPlan
from apps.tenants.models import Tenant, TenantUser


class TenantIsolationModelTests(TestCase):
    def setUp(self):
        self.tenant_a = Tenant.objects.create(name="کلینیک الف", slug="clinic-a")
        self.tenant_b = Tenant.objects.create(name="کلینیک ب", slug="clinic-b")
        self.plan = SubscriptionPlan.objects.create(
            name="پلن پایه",
            code="starter",
            monthly_price=500000,
            message_quota=1000,
            max_users=3,
            max_customers=200,
        )

    def test_tenant_scoped_model_requires_tenant_id(self):
        user = TenantUser(full_name="بدون مستأجر", phone="09120000000")
        with self.assertRaises(ValidationError):
            user.save()

    def test_contextvar_isolates_default_manager_queries(self):
        TenantUser.unscoped.create(
            tenant_id=self.tenant_a.id,
            full_name="کاربر الف",
            email="user@clinic.ir",
            role=TenantUser.Role.ADMIN,
        )
        TenantUser.unscoped.create(
            tenant_id=self.tenant_b.id,
            full_name="کاربر ب",
            email="user@clinic.ir",
            role=TenantUser.Role.STAFF,
        )

        token = set_current_tenant_id(self.tenant_a.id)
        try:
            users_a = list(TenantUser.objects.all())
            self.assertEqual(len(users_a), 1)
            self.assertEqual(users_a[0].tenant_id, self.tenant_a.id)
            self.assertEqual(users_a[0].full_name, "کاربر الف")
        finally:
            reset_current_tenant_id(token)

        self.assertEqual(TenantUser.objects.for_tenant(self.tenant_b.id).count(), 1)

    def test_unique_email_per_tenant_allows_cross_tenant_same_email(self):
        TenantUser.unscoped.create(
            tenant_id=self.tenant_a.id,
            full_name="علی",
            email="shared@example.com",
        )
        # Same email in different tenant succeeds
        TenantUser.unscoped.create(
            tenant_id=self.tenant_b.id,
            full_name="علی ب",
            email="shared@example.com",
        )
        # Duplicate email in same tenant fails
        with self.assertRaises(IntegrityError):
            TenantUser.unscoped.create(
                tenant_id=self.tenant_a.id,
                full_name="علی تکراری",
                email="shared@example.com",
            )

    def test_tenant_user_requires_phone_or_email(self):
        user = TenantUser(tenant_id=self.tenant_a.id, full_name="ناقص")
        with self.assertRaises(ValidationError):
            user.full_clean()

    def test_subscription_lifecycle_and_validation(self):
        now = timezone.now()
        bad_sub = Subscription(
            tenant_id=self.tenant_a.id,
            plan=self.plan,
            starts_at=now,
            ends_at=now - timedelta(days=1),
        )
        with self.assertRaises(ValidationError):
            bad_sub.full_clean()

        sub = Subscription.unscoped.create(
            tenant_id=self.tenant_a.id,
            plan=self.plan,
            status=Subscription.Status.TRIAL,
            starts_at=now,
            ends_at=now + timedelta(days=14),
            used_quota=250,
        )
        self.assertEqual(sub.remaining_quota, 750)
        self.assertTrue(sub.is_currently_active)

        sub.activate(duration_days=30)
        self.assertEqual(sub.status, Subscription.Status.ACTIVE)

        sub.suspend()
        self.assertEqual(sub.status, Subscription.Status.SUSPENDED)
        self.assertFalse(sub.is_currently_active)

    def test_activity_log_isolation(self):
        record_activity(
            tenant_id=self.tenant_a.id,
            action="test.a",
            correlation_id=uuid.uuid4(),
        )
        record_activity(
            tenant_id=self.tenant_b.id,
            action="test.b",
            correlation_id=uuid.uuid4(),
        )
        self.assertEqual(ActivityLog.objects.for_tenant(self.tenant_a.id).count(), 1)
        self.assertEqual(
            ActivityLog.objects.for_tenant(self.tenant_a.id).first().action, "test.a"
        )
