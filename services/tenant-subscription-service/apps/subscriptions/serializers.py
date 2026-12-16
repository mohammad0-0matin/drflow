"""Serializers for SubscriptionPlan and Subscription."""

from datetime import timedelta
from django.utils import timezone
from rest_framework import serializers

from decimal import Decimal
from apps.subscriptions.models import (
    PaymentTransaction,
    Subscription,
    SubscriptionPlan,
)


class SubscriptionPlanSerializer(serializers.ModelSerializer):
    class Meta:
        model = SubscriptionPlan
        fields = [
            "id",
            "name",
            "code",
            "monthly_price",
            "message_quota",
            "max_users",
            "max_customers",
            "features_json",
            "is_active",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at"]


class SubscriptionSerializer(serializers.ModelSerializer):
    plan_detail = SubscriptionPlanSerializer(source="plan", read_only=True)
    total_quota = serializers.IntegerField(read_only=True)
    remaining_quota = serializers.IntegerField(read_only=True)
    starts_at = serializers.DateTimeField(required=False)
    ends_at = serializers.DateTimeField(required=False)

    class Meta:
        model = Subscription
        fields = [
            "id",
            "tenant_id",
            "plan",
            "plan_detail",
            "status",
            "starts_at",
            "ends_at",
            "used_quota",
            "extra_quota",
            "total_quota",
            "remaining_quota",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "tenant_id",
            "used_quota",
            "extra_quota",
            "created_at",
            "updated_at",
        ]

    def validate(self, attrs):
        starts_at = attrs.get("starts_at", getattr(self.instance, "starts_at", None))
        ends_at = attrs.get("ends_at", getattr(self.instance, "ends_at", None))

        if not self.instance:
            if starts_at is None:
                starts_at = timezone.now()
                attrs["starts_at"] = starts_at
            if ends_at is None:
                ends_at = starts_at + timedelta(days=30)
                attrs["ends_at"] = ends_at

        if starts_at and ends_at and ends_at <= starts_at:
            raise serializers.ValidationError(
                {"ends_at": "تاریخ پایان اشتراک باید بعد از تاریخ شروع باشد."}
            )

        plan = attrs.get("plan")
        if plan is not None and not plan.is_active:
            raise serializers.ValidationError({"plan": "پلن انتخاب‌شده غیرفعال است."})

        return attrs


class SubscriptionActivateSerializer(serializers.Serializer):
    duration_days = serializers.IntegerField(min_value=1, max_value=3650, required=False)


class SubscriptionSuspendSerializer(serializers.Serializer):
    reason = serializers.CharField(max_length=255, required=False, default="admin_suspended")


class PaymentTransactionSerializer(serializers.ModelSerializer):
    class Meta:
        model = PaymentTransaction
        fields = [
            "id",
            "tenant_id",
            "transaction_type",
            "subscription",
            "reference_id",
            "amount",
            "status",
            "gateway_ref",
            "metadata_json",
            "created_at",
        ]
        read_only_fields = fields


class SimulatePaymentSerializer(serializers.Serializer):
    tenant_id = serializers.UUIDField(required=False, allow_null=True)
    transaction_type = serializers.ChoiceField(
        choices=PaymentTransaction.TransactionType.choices,
        default=PaymentTransaction.TransactionType.SUBSCRIPTION,
    )
    status = serializers.ChoiceField(
        choices=[
            (PaymentTransaction.Status.SUCCESS, "موفق"),
            (PaymentTransaction.Status.FAILED, "ناموفق"),
        ],
        default=PaymentTransaction.Status.SUCCESS,
    )
    amount = serializers.DecimalField(
        max_digits=14,
        decimal_places=2,
        required=False,
        default=Decimal("0"),
        min_value=Decimal("0"),
    )
    subscription_id = serializers.UUIDField(required=False, allow_null=True)
    plan_id = serializers.UUIDField(required=False, allow_null=True)
    reference_id = serializers.CharField(max_length=64, required=False, allow_blank=True, default="")
    duration_days = serializers.IntegerField(min_value=1, max_value=3650, required=False, default=30)
