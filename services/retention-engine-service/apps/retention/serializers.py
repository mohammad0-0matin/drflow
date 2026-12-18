"""DRF serializers for patients, retention rules, follow-up schedules, conversions, and public tokens."""

from decimal import Decimal
from rest_framework import serializers

from apps.retention.models import (
    Appointment,
    BroadcastCampaign,
    FollowUpSchedule,
    Patient,
    RetentionRule,
    ReturnConversion,
    Service,
)


class PatientSerializer(serializers.ModelSerializer):
    class Meta:
        model = Patient
        fields = [
            "id",
            "tenant_id",
            "full_name",
            "phone",
            "email",
            "opted_out",
            "external_ref",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "tenant_id", "created_at", "updated_at"]


class RetentionRuleSerializer(serializers.ModelSerializer):
    class Meta:
        model = RetentionRule
        fields = [
            "id",
            "tenant_id",
            "title",
            "category",
            "trigger_after_days",
            "discount_code_prefix",
            "channel",
            "template_code",
            "estimated_cost",
            "is_active",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "tenant_id", "created_at", "updated_at"]


class ServiceSerializer(serializers.ModelSerializer):
    class Meta:
        model = Service
        fields = [
            "id",
            "tenant_id",
            "title",
            "duration_minutes",
            "price",
            "default_followup_days",
            "is_active",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "tenant_id", "created_at", "updated_at"]


class AppointmentSerializer(serializers.ModelSerializer):
    service_title = serializers.CharField(source="service.title", read_only=True)
    service_price = serializers.DecimalField(
        source="service.price", max_digits=14, decimal_places=2, read_only=True
    )

    class Meta:
        model = Appointment
        fields = [
            "id",
            "tenant_id",
            "patient_phone",
            "patient_name",
            "service",
            "service_title",
            "service_price",
            "scheduled_at",
            "status",
            "prepayment_paid",
            "prepayment_amount",
            "payment_ref",
            "discount_code",
            "notes",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "tenant_id",
            "status",
            "prepayment_amount",
            "created_at",
            "updated_at",
        ]


class AppointmentBookSerializer(serializers.Serializer):
    tenant_id = serializers.UUIDField(required=False, allow_null=True)
    service_id = serializers.UUIDField()
    scheduled_at = serializers.DateTimeField()
    patient_phone = serializers.CharField(max_length=32, required=False, allow_blank=True)
    patient_name = serializers.CharField(max_length=255)
    prepayment_paid = serializers.BooleanField(required=False, default=False)
    payment_ref = serializers.CharField(max_length=120, required=False, allow_blank=True, default="")
    discount_code = serializers.CharField(max_length=64, required=False, allow_blank=True, default="")
    notes = serializers.CharField(required=False, allow_blank=True, default="")


class AppointmentStatusUpdateSerializer(serializers.Serializer):
    status = serializers.ChoiceField(
        choices=[
            (Appointment.Status.COMPLETED, "انجام‌شده"),
            (Appointment.Status.NO_SHOW, "عدم حضور"),
            (Appointment.Status.CANCELLED, "لغوشده"),
        ]
    )
    no_show_expire_days = serializers.IntegerField(min_value=1, max_value=90, required=False, default=7)


class FollowUpScheduleSerializer(serializers.ModelSerializer):
    patient_name = serializers.CharField(source="patient.full_name", read_only=True)
    rule_title = serializers.CharField(source="rule.title", read_only=True)

    class Meta:
        model = FollowUpSchedule
        fields = [
            "id",
            "tenant_id",
            "patient",
            "patient_name",
            "rule",
            "rule_title",
            "source_appointment",
            "visit_date",
            "scheduled_for",
            "status",
            "is_no_show_recovery",
            "expires_at",
            "token_code",
            "discount_code",
            "last_error",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "tenant_id",
            "token_code",
            "last_error",
            "created_at",
            "updated_at",
        ]

    def validate(self, attrs):
        request = self.context.get("request")
        tenant_id = getattr(request, "tenant_id", None)
        patient = attrs.get("patient")
        rule = attrs.get("rule")

        if tenant_id is not None:
            if patient is not None and str(patient.tenant_id) != str(tenant_id):
                raise serializers.ValidationError(
                    {"patient": "بیمار انتخاب‌شده متعلق به این مستأجر نیست."}
                )
            if rule is not None and str(rule.tenant_id) != str(tenant_id):
                raise serializers.ValidationError(
                    {"rule": "قانون انتخاب‌شده متعلق به این مستأجر نیست."}
                )
        return attrs


class RegisterVisitSerializer(serializers.Serializer):
    patient_id = serializers.UUIDField()
    rule_id = serializers.UUIDField(required=False, allow_null=True)
    visit_date = serializers.DateTimeField(required=False)


class ReturnConversionSerializer(serializers.ModelSerializer):
    class Meta:
        model = ReturnConversion
        fields = [
            "id",
            "tenant_id",
            "schedule",
            "patient",
            "converted_at",
            "revenue_amount",
            "cost_amount",
            "notes",
            "created_at",
        ]
        read_only_fields = fields


class PublicFollowUpConfirmSerializer(serializers.Serializer):
    revenue_amount = serializers.DecimalField(
        max_digits=14,
        decimal_places=2,
        required=False,
        default=Decimal("0"),
        min_value=Decimal("0"),
    )
    cost_amount = serializers.DecimalField(
        max_digits=14,
        decimal_places=2,
        required=False,
        allow_null=True,
        min_value=Decimal("0"),
    )
    notes = serializers.CharField(required=False, allow_blank=True, default="")


class BroadcastCampaignSerializer(serializers.ModelSerializer):
    bookings_count = serializers.IntegerField(read_only=True, default=0)

    class Meta:
        model = BroadcastCampaign
        fields = [
            "id",
            "tenant_id",
            "title",
            "discount_percent",
            "discount_code",
            "message_template",
            "expires_at",
            "status",
            "target_count",
            "excluded_opted_out_count",
            "bookings_count",
            "sent_at",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields


class BroadcastCampaignCreateSerializer(serializers.Serializer):
    title = serializers.CharField(max_length=255)
    discount_percent = serializers.IntegerField(min_value=1, max_value=90)
    discount_code = serializers.CharField(
        max_length=64, required=False, allow_blank=True, default=""
    )
    message_template = serializers.CharField()
    expires_at = serializers.DateTimeField(required=False, allow_null=True)
    duration_days = serializers.IntegerField(
        required=False, min_value=1, max_value=90, default=7
    )
