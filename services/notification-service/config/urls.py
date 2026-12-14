"""Root URL configuration for notification-service."""

from django.contrib import admin
from django.urls import include, path
from rest_framework.routers import DefaultRouter

from apps.core.views import ActivityLogViewSet, HealthCheckView
from apps.notifications.views import (
    MessageDispatchViewSet,
    NotificationPreferenceViewSet,
    PublicUnsubscribeByTokenView,
    PublicUnsubscribeView,
)

router = DefaultRouter()
router.register(r"dispatches", MessageDispatchViewSet, basename="message-dispatch")
router.register(r"preferences", NotificationPreferenceViewSet, basename="notification-preference")
router.register(r"activity-logs", ActivityLogViewSet, basename="activity-log")

urlpatterns = [
    path("admin/", admin.site.urls),
    path("health/", HealthCheckView.as_view(), name="health-root"),
    path("api/health/", HealthCheckView.as_view(), name="health-api"),
    path(
        "api/public/unsubscribe/",
        PublicUnsubscribeView.as_view(),
        name="public-unsubscribe",
    ),
    path(
        "api/public/unsubscribe/<str:token>/",
        PublicUnsubscribeByTokenView.as_view(),
        name="public-unsubscribe-by-token",
    ),
    path("api/", include(router.urls)),
]
