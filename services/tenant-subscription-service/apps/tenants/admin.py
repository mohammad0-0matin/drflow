from django.contrib import admin
from apps.tenants.models import Tenant, TenantUser


@admin.register(Tenant)
class TenantAdmin(admin.ModelAdmin):
    list_display = ("name", "slug", "is_active", "created_at")
    list_filter = ("is_active",)
    search_fields = ("name", "slug")


@admin.register(TenantUser)
class TenantUserAdmin(admin.ModelAdmin):
    list_display = ("full_name", "tenant_id", "role", "phone", "email", "is_active")
    list_filter = ("role", "is_active")
    search_fields = ("full_name", "phone", "email", "tenant_id")

    def get_queryset(self, request):
        return TenantUser.unscoped.all()
