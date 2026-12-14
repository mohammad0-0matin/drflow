"""Root URL configuration for tenant-subscription-service."""

from django.contrib import admin
from django.urls import include, path
from rest_framework.routers import DefaultRouter

from apps.core.views import ActivityLogViewSet, HealthCheckView
from apps.subscriptions.views import SubscriptionPlanViewSet, SubscriptionViewSet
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
    path("api/", include(router.urls)),
]
