"""Unit tests for retention-engine-service models and multi-tenant isolation."""

from datetime import timedelta
import uuid
from django.core.exceptions import ValidationError
from django.db import IntegrityError
from django.test import TestCase
from django.utils import timezone

from apps.core.context import reset_current_tenant_id, set_current_tenant_id
from apps.core.models import ActivityLog, record_activity
from apps.retention.models import FollowUpSchedule, Patient, RetentionRule


class RetentionModelIsolationTests(TestCase):
    def setUp(self):
        self.tenant_a = uuid.uuid4()
        self.tenant_b = uuid.uuid4()

    def test_tenant_scoped_model_requires_tenant_id(self):
        patient = Patient(full_name="بدون مستأجر", phone="09120000001")
        with self.assertRaises(ValidationError):
            patient.save()

    def test_contextvar_isolates_queries_across_tenants(self):
        Patient.unscoped.create(
            tenant_id=self.tenant_a, full_name="بیمار الف", phone="09121111111"
        )
        Patient.unscoped.create(
            tenant_id=self.tenant_b, full_name="بیمار ب", phone="09121111111"
        )

        token = set_current_tenant_id(self.tenant_a)
        try:
            patients_a = list(Patient.objects.all())
            self.assertEqual(len(patients_a), 1)
            self.assertEqual(patients_a[0].tenant_id, self.tenant_a)
            self.assertEqual(patients_a[0].full_name, "بیمار الف")
        finally:
            reset_current_tenant_id(token)

        self.assertEqual(Patient.objects.for_tenant(self.tenant_b).count(), 1)

    def test_unique_phone_per_tenant_allows_same_phone_different_tenants(self):
        Patient.unscoped.create(
            tenant_id=self.tenant_a, full_name="مریم", phone="09123334444"
        )
        Patient.unscoped.create(
            tenant_id=self.tenant_b, full_name="مریم ب", phone="09123334444"
        )
        with self.assertRaises(IntegrityError):
            Patient.unscoped.create(
                tenant_id=self.tenant_a, full_name="مریم تکراری", phone="09123334444"
            )

    def test_cross_tenant_schedule_foreign_keys_rejected(self):
        patient_a = Patient.unscoped.create(
            tenant_id=self.tenant_a, full_name="سارا", phone="09125556666"
        )
        rule_b = RetentionRule.unscoped.create(
            tenant_id=self.tenant_b,
            title="چکاپ ۶ ماهه",
            category=RetentionRule.Category.CHECKUP,
            trigger_after_days=180,
        )
        schedule = FollowUpSchedule(
            tenant_id=self.tenant_a,
            patient=patient_a,
            rule=rule_b,
            scheduled_for=timezone.now() + timedelta(days=180),
        )
        with self.assertRaises(ValidationError):
            schedule.full_clean()

    def test_activity_log_isolation(self):
        record_activity(tenant_id=self.tenant_a, action="rule.created")
        record_activity(tenant_id=self.tenant_b, action="rule.deleted")
        self.assertEqual(ActivityLog.objects.for_tenant(self.tenant_a).count(), 1)
        self.assertEqual(
            ActivityLog.objects.for_tenant(self.tenant_a).first().action, "rule.created"
        )
