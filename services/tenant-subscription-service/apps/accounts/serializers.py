"""Serializers for dual authentication endpoints and unified user profile."""

from rest_framework import serializers

from apps.accounts.models import User


class OTPRequestSerializer(serializers.Serializer):
    phone = serializers.CharField(max_length=32)


class OTPVerifySerializer(serializers.Serializer):
    phone = serializers.CharField(max_length=32)
    code = serializers.CharField(max_length=6)
    full_name = serializers.CharField(max_length=255, required=False, allow_blank=True)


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
            "is_platform_admin",
            "tenant_id",
            "tenant_name",
            "has_password",
            "is_active",
            "created_at",
        ]
        read_only_fields = fields
