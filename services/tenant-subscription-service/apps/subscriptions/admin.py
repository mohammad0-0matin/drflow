from django.contrib import admin
from apps.subscriptions.models import Subscription, SubscriptionPlan


@admin.register(SubscriptionPlan)
class SubscriptionPlanAdmin(admin.ModelAdmin):
    list_display = ("name", "code", "monthly_price", "message_quota", "max_users", "is_active")
    list_filter = ("is_active",)
    search_fields = ("name", "code")


@admin.register(Subscription)
class SubscriptionAdmin(admin.ModelAdmin):
    list_display = ("tenant_id", "plan", "status", "used_quota", "starts_at", "ends_at")
    list_filter = ("status",)
    search_fields = ("tenant_id", "plan__code")

    def get_queryset(self, request):
        return Subscription.unscoped.all()
