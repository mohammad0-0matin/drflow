from django.contrib import admin
from apps.accounts.models import OTPCode, User


@admin.register(User)
class AccountUserAdmin(admin.ModelAdmin):
    list_display = ("phone", "full_name", "role", "tenant", "is_active", "created_at")
    list_filter = ("role", "is_active")
    search_fields = ("phone", "full_name")


@admin.register(OTPCode)
class OTPCodeAdmin(admin.ModelAdmin):
    list_display = ("phone", "code", "is_used", "expires_at", "created_at")
    list_filter = ("is_used",)
    search_fields = ("phone",)
