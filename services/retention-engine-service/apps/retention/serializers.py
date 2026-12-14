"""DRF serializers for patients, retention rules, follow-up schedules, conversions, and public tokens."""

from decimal import Decimal
from rest_framework import serializers

from apps.retention.models import (
    FollowUpSchedule,
    Patient,
    RetentionRule,
    ReturnConversion,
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
            "visit_date",
            "scheduled_for",
            "status",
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
