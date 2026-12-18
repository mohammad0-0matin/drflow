"""Serializers for Tenant and TenantUser."""

from rest_framework import serializers

from apps.tenants.models import Tenant, TenantUser


class TenantSerializer(serializers.ModelSerializer):
    owner_phone = serializers.SerializerMethodField(read_only=True)

    class Meta:
        model = Tenant
        fields = [
            "id",
            "name",
            "slug",
            "business_category",
            "requires_prepayment",
            "prepayment_amount",
            "timezone",
            "locale",
            "is_active",
            "owner_phone",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "owner_phone", "created_at", "updated_at"]

    def get_owner_phone(self, obj) -> str:
        return obj.owner.phone if obj.owner else ""


class TenantUserSerializer(serializers.ModelSerializer):
    class Meta:
        model = TenantUser
        fields = [
            "id",
            "tenant_id",
            "full_name",
            "phone",
            "email",
            "role",
            "is_active",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "tenant_id", "created_at", "updated_at"]

    def validate(self, attrs):
        phone = attrs.get("phone", getattr(self.instance, "phone", ""))
        email = attrs.get("email", getattr(self.instance, "email", ""))
        if not (phone or "").strip() and not (email or "").strip():
            raise serializers.ValidationError(
                "حداقل یکی از فیلدهای شماره تماس (phone) یا ایمیل (email) الزامی است."
            )
        return attrs
