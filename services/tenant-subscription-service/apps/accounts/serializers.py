"""Serializers for dual authentication endpoints and user profile."""

from rest_framework import serializers

from apps.accounts.models import User


class OTPRequestSerializer(serializers.Serializer):
    phone = serializers.CharField(max_length=32)


class OTPVerifySerializer(serializers.Serializer):
    phone = serializers.CharField(max_length=32)
    code = serializers.CharField(max_length=6)
    full_name = serializers.CharField(max_length=255, required=False, allow_blank=True)
    role = serializers.ChoiceField(
        choices=[
            (User.Role.CUSTOMER, "مشتری"),
            (User.Role.TENANT_OWNER, "مالک سازمان"),
        ],
        required=False,
        default=User.Role.CUSTOMER,
    )
    tenant_id = serializers.UUIDField(required=False, allow_null=True)


class PasswordLoginSerializer(serializers.Serializer):
    phone = serializers.CharField(max_length=32)
    password = serializers.CharField(max_length=128)


class SetPasswordSerializer(serializers.Serializer):
    password = serializers.CharField(min_length=6, max_length=128)


class UserProfileSerializer(serializers.ModelSerializer):
    has_password = serializers.BooleanField(read_only=True)
    tenant_name = serializers.CharField(source="tenant.name", read_only=True, default="")

    class Meta:
        model = User
        fields = [
            "id",
            "phone",
            "full_name",
            "role",
            "tenant_id",
            "tenant_name",
            "has_password",
            "is_active",
            "created_at",
        ]
        read_only_fields = fields
