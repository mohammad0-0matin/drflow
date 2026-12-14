"""Serializers for core models."""

from rest_framework import serializers

from apps.core.models import ActivityLog


class ActivityLogSerializer(serializers.ModelSerializer):
    class Meta:
        model = ActivityLog
        fields = [
            "id",
            "tenant_id",
            "actor_type",
            "actor_id",
            "action",
            "description",
            "correlation_id",
            "event_id",
            "metadata_json",
            "created_at",
        ]
        read_only_fields = fields
