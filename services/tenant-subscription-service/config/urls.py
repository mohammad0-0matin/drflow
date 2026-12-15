"""Root URL configuration for tenant-subscription-service."""

from django.contrib import admin
from django.urls import include, path
from rest_framework.routers import DefaultRouter

from apps.accounts.views import (
    AuthMeView,
    OTPRequestView,
    OTPVerifyView,
    PasswordLoginView,
    SetPasswordView,
)
from apps.core.views import ActivityLogViewSet, HealthCheckView
from apps.subscriptions.views import (
    SimulatePaymentView,
    SubscriptionPlanViewSet,
    SubscriptionViewSet,
)
from apps.tenants.views import TenantUserViewSet, TenantViewSet

router = DefaultRouter()
router.register(r"tenants", TenantViewSet, basename="tenant")
router.register(r"users", TenantUserViewSet, basename="tenant-user")
router.register(r"plans", SubscriptionPlanViewSet, basename="subscription-plan")
router.register(r"subscriptions", SubscriptionViewSet, basename="subscription")
router.register(r"activity-logs", ActivityLogViewSet, basename="activity-log")

urlpatterns = [
    path("admin/", admin.site.urls),
    path("health/", HealthCheckView.as_view(), name="health-root"),
    path("api/health/", HealthCheckView.as_view(), name="health-api"),
    path("api/auth/otp/request/", OTPRequestView.as_view(), name="auth-otp-request"),
    path("api/auth/otp/verify/", OTPVerifyView.as_view(), name="auth-otp-verify"),
    path("api/auth/login/", PasswordLoginView.as_view(), name="auth-login"),
    path("api/auth/set-password/", SetPasswordView.as_view(), name="auth-set-password"),
    path("api/auth/me/", AuthMeView.as_view(), name="auth-me"),
    path("api/payments/simulate/", SimulatePaymentView.as_view(), name="payments-simulate"),
    path("api/", include(router.urls)),
]
