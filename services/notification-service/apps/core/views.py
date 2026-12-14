"""Core views: HealthCheckView and tenant-scoped ActivityLogViewSet."""

from django.conf import settings
from django.db import connections
from django.db.utils import OperationalError
from rest_framework import status, viewsets
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.models import ActivityLog
from apps.core.permissions import RequireValidTenant
from apps.core.serializers import ActivityLogSerializer


class HealthCheckView(APIView):
    """Liveness and database connectivity check endpoint."""

    authentication_classes = []
    permission_classes = []

    def get(self, request):
        db_ok = True
        db_error = None
        try:
            with connections["default"].cursor() as cursor:
                cursor.execute("SELECT 1")
                cursor.fetchone()
        except OperationalError as exc:
            db_ok = False
            db_error = str(exc)

        payload = {
            "status": "ok" if db_ok else "degraded",
            "service": settings.SERVICE_NAME,
            "database": "ok" if db_ok else "error",
        }
        if db_error:
            payload["detail"] = db_error

        return Response(
            payload,
            status=status.HTTP_200_OK if db_ok else status.HTTP_503_SERVICE_UNAVAILABLE,
        )


class ActivityLogViewSet(viewsets.ReadOnlyModelViewSet):
    """Read-only endpoint exposing activity logs strictly scoped to X-Tenant-ID."""

    serializer_class = ActivityLogSerializer
    permission_classes = [RequireValidTenant]

    def get_queryset(self):
        qs = ActivityLog.objects.for_tenant(self.request.tenant_id)
        action = self.request.query_params.get("action")
        actor_type = self.request.query_params.get("actor_type")
        if action:
            qs = qs.filter(action=action)
        if actor_type:
            qs = qs.filter(actor_type=actor_type)
        return qs
