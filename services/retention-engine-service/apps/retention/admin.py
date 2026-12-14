from django.contrib import admin
from apps.retention.models import (
    FollowUpSchedule,
    Patient,
    RetentionRule,
    ReturnConversion,
)


@admin.register(Patient)
class PatientAdmin(admin.ModelAdmin):
    list_display = ("full_name", "phone", "tenant_id", "opted_out", "created_at")
    list_filter = ("opted_out",)
    search_fields = ("full_name", "phone", "external_ref", "tenant_id")

    def get_queryset(self, request):
        return Patient.unscoped.all()


@admin.register(RetentionRule)
class RetentionRuleAdmin(admin.ModelAdmin):
    list_display = ("title", "tenant_id", "category", "trigger_after_days", "channel", "is_active")
    list_filter = ("category", "channel", "is_active")
    search_fields = ("title", "tenant_id")

    def get_queryset(self, request):
        return RetentionRule.unscoped.all()


@admin.register(FollowUpSchedule)
class FollowUpScheduleAdmin(admin.ModelAdmin):
    list_display = ("token_code", "tenant_id", "patient", "rule", "status", "scheduled_for")
    list_filter = ("status",)
    search_fields = ("token_code", "tenant_id", "patient__full_name", "patient__phone")

    def get_queryset(self, request):
        return FollowUpSchedule.unscoped.all()


@admin.register(ReturnConversion)
class ReturnConversionAdmin(admin.ModelAdmin):
    list_display = ("schedule", "tenant_id", "patient", "revenue_amount", "cost_amount", "converted_at")
    search_fields = ("tenant_id", "patient__full_name", "schedule__token_code")

    def get_queryset(self, request):
        return ReturnConversion.unscoped.all()
