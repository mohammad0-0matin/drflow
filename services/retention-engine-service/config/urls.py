"""Root URL configuration for retention-engine-service."""

from django.contrib import admin
from django.urls import include, path
from rest_framework.routers import DefaultRouter

from apps.core.views import ActivityLogViewSet, HealthCheckView
from apps.retention.views import (
    AppointmentBookView,
    AppointmentViewSet,
    BroadcastCampaignViewSet,
    FollowUpScheduleViewSet,
    MyAppointmentsView,
    PatientViewSet,
    PublicFollowUpConfirmView,
    PublicFollowUpDetailView,
    PublicTenantListView,
    PublicTenantServicesView,
    ROIAnalyticsView,
    RegisterVisitView,
    RetentionRuleViewSet,
    ServiceViewSet,
)

router = DefaultRouter()
router.register(r"patients", PatientViewSet, basename="patient")
router.register(r"retention-rules", RetentionRuleViewSet, basename="retention-rule")
router.register(r"schedules", FollowUpScheduleViewSet, basename="followup-schedule")
router.register(r"services", ServiceViewSet, basename="service")
router.register(r"appointments", AppointmentViewSet, basename="appointment")
router.register(r"campaigns", BroadcastCampaignViewSet, basename="campaign")
router.register(r"activity-logs", ActivityLogViewSet, basename="activity-log")

urlpatterns = [
    path("admin/", admin.site.urls),
    path("health/", HealthCheckView.as_view(), name="health-root"),
    path("api/health/", HealthCheckView.as_view(), name="health-api"),
    path("api/visits/", RegisterVisitView.as_view(), name="register-visit"),
    path("api/analytics/roi/", ROIAnalyticsView.as_view(), name="analytics-roi"),
    path("api/appointments/book/", AppointmentBookView.as_view(), name="appointment-book"),
    path("api/appointments/my/", MyAppointmentsView.as_view(), name="appointment-my"),
    path("api/public/tenants/", PublicTenantListView.as_view(), name="public-tenants"),
    path(
        "api/public/tenants/<uuid:tenant_id>/services/",
        PublicTenantServicesView.as_view(),
        name="public-tenant-services",
    ),
    path(
        "api/public/followups/<str:token_code>/",
        PublicFollowUpDetailView.as_view(),
        name="public-followup-detail",
    ),
    path(
        "api/public/followups/<str:token_code>/confirm/",
        PublicFollowUpConfirmView.as_view(),
        name="public-followup-confirm",
    ),
    path("api/", include(router.urls)),
]
