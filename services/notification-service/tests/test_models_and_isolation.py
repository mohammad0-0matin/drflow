"""Unit tests for notification-service models and multi-tenant isolation."""

import uuid
from django.core.exceptions import ValidationError
from django.db import IntegrityError
from django.test import TestCase

from apps.core.context import reset_current_tenant_id, set_current_tenant_id
from apps.core.models import ActivityLog, record_activity
from apps.notifications.models import (
    DeliveryLog,
    MessageDispatch,
    NotificationPreference,
)


class NotificationModelIsolationTests(TestCase):
    def setUp(self):
        self.tenant_a = uuid.uuid4()
        self.tenant_b = uuid.uuid4()

    def test_tenant_scoped_model_requires_tenant_id(self):
        pref = NotificationPreference(recipient_phone="+989121234567")
        with self.assertRaises(ValidationError):
            pref.save()

    def test_contextvar_isolates_queries_across_tenants(self):
        NotificationPreference.unscoped.create(
            tenant_id=self.tenant_a, recipient_phone="+989121111111"
        )
        NotificationPreference.unscoped.create(
            tenant_id=self.tenant_b, recipient_phone="+989121111111"
        )

        token = set_current_tenant_id(self.tenant_a)
        try:
            prefs_a = list(NotificationPreference.objects.all())
            self.assertEqual(len(prefs_a), 1)
            self.assertEqual(prefs_a[0].tenant_id, self.tenant_a)
        finally:
            reset_current_tenant_id(token)

        self.assertEqual(
            NotificationPreference.objects.for_tenant(self.tenant_b).count(), 1
        )

    def test_unique_contact_per_tenant_and_channel_preferences(self):
        pref_a = NotificationPreference.unscoped.create(
            tenant_id=self.tenant_a,
            recipient_phone="+989122223333",
            allow_sms=True,
            allow_email=False,
        )
        self.assertTrue(pref_a.allows_channel("sms"))
        self.assertFalse(pref_a.allows_channel("email"))

        pref_a.opted_out = True
        self.assertFalse(pref_a.allows_channel("sms"))

        # Same phone in different tenant allowed
        NotificationPreference.unscoped.create(
            tenant_id=self.tenant_b, recipient_phone="+989122223333"
        )

        # Duplicate phone in same tenant fails
        with self.assertRaises(IntegrityError):
            NotificationPreference.unscoped.create(
                tenant_id=self.tenant_a, recipient_phone="+989122223333"
            )

    def test_cross_tenant_delivery_log_rejected(self):
        dispatch_b = MessageDispatch.unscoped.create(
            tenant_id=self.tenant_b,
            recipient_phone="+989123334455",
            channel=MessageDispatch.Channel.SMS,
        )
        log = DeliveryLog(
            tenant_id=self.tenant_a,
            dispatch=dispatch_b,
            status=MessageDispatch.Status.SENT,
        )
        with self.assertRaises(ValidationError):
            log.full_clean()

    def test_activity_log_isolation(self):
        record_activity(tenant_id=self.tenant_a, action="notif.a")
        record_activity(tenant_id=self.tenant_b, action="notif.b")
        self.assertEqual(ActivityLog.objects.for_tenant(self.tenant_a).count(), 1)
        self.assertEqual(
            ActivityLog.objects.for_tenant(self.tenant_a).first().action, "notif.a"
        )
