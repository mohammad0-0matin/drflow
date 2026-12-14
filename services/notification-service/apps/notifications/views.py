"""DRF ViewSets and APIViews for dispatches, preferences, and public unsubscribe."""

from django.db import transaction
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.context import get_current_correlation_id
from apps.core.models import ActivityLog, record_activity
from apps.core.permissions import RequireValidTenant
from apps.notifications.models import MessageDispatch, NotificationPreference
from apps.notifications.serializers import (
    MessageDispatchSerializer,
    NotificationPreferenceSerializer,
    PublicUnsubscribeSerializer,
)
from apps.notifications.services import (
    PreferenceNotFoundError,
    execute_dispatch,
    mark_dispatch_delivered,
    unsubscribe_recipient,
)


class MessageDispatchViewSet(viewsets.ReadOnlyModelViewSet):
    """Tenant-isolated read + retry/mark-delivered actions for MessageDispatches."""

    serializer_class = MessageDispatchSerializer
    permission_classes = [RequireValidTenant]

    def get_queryset(self):
        qs = MessageDispatch.objects.for_tenant(self.request.tenant_id).prefetch_related(
            "delivery_logs"
        )
        status_filter = self.request.query_params.get("status")
        channel_filter = self.request.query_params.get("channel")
        if status_filter:
            qs = qs.filter(status=status_filter)
        if channel_filter:
            qs = qs.filter(channel=channel_filter)
        return qs

    @action(detail=True, methods=["post"], url_path="retry")
    def retry(self, request, pk=None):
        dispatch = self.get_object()
        if dispatch.status in {
            MessageDispatch.Status.SENT,
            MessageDispatch.Status.DELIVERED,
        }:
            return Response(
                {"detail": "این پیام قبلاً با موفقیت ارسال یا تحویل شده است."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        dispatch.retry_count += 1
        # Clear previous simulated failure flag on explicit retry if requested
        if request.data.get("clear_simulated_failure"):
            payload = dict(dispatch.payload_json or {})
            payload.pop("simulate_failure", None)
            dispatch.payload_json = payload
            dispatch.save(update_fields=["retry_count", "payload_json", "updated_at"])
        else:
            dispatch.save(update_fields=["retry_count", "updated_at"])

        execute_dispatch(
            dispatch,
            correlation_id=getattr(
                request, "correlation_id", get_current_correlation_id()
            ),
        )
        updated = self.get_object()
        return Response(self.get_serializer(updated).data, status=status.HTTP_200_OK)

    @action(detail=True, methods=["post"], url_path="mark-delivered")
    def mark_delivered(self, request, pk=None):
        dispatch = self.get_object()
        if dispatch.status not in {
            MessageDispatch.Status.SENT,
            MessageDispatch.Status.DELIVERED,
        }:
            return Response(
                {"detail": "فقط پیام‌های ارسال‌شده می‌توانند به تحویل‌شده تغییر وضعیت دهند."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        mark_dispatch_delivered(
            dispatch,
            correlation_id=getattr(
                request, "correlation_id", get_current_correlation_id()
            ),
        )
        updated = self.get_object()
        return Response(self.get_serializer(updated).data, status=status.HTTP_200_OK)


class NotificationPreferenceViewSet(viewsets.ModelViewSet):
    """Tenant-isolated CRUD for recipient communication preferences."""

    serializer_class = NotificationPreferenceSerializer
    permission_classes = [RequireValidTenant]

    def get_queryset(self):
        return NotificationPreference.objects.for_tenant(self.request.tenant_id)

    def _assert_no_tenant_mismatch(self):
        body_tenant = self.request.data.get("tenant_id")
        if body_tenant is not None and str(body_tenant) != str(self.request.tenant_id):
            raise PermissionDenied("ارسال tenant_id مغایر با هدر X-Tenant-ID مجاز نیست.")

    def perform_create(self, serializer):
        self._assert_no_tenant_mismatch()
        tenant_id = self.request.tenant_id
        with transaction.atomic():
            pref = serializer.save(tenant_id=tenant_id)
            record_activity(
                tenant_id=tenant_id,
                actor_type=ActivityLog.ActorType.USER,
                actor_id=str(pref.id),
                action="preference.created",
                description="ترجیحات ارتباطی مخاطب ثبت شد.",
                correlation_id=getattr(self.request, "correlation_id", None),
                metadata={
                    "preference_id": str(pref.id),
                    "opted_out": pref.opted_out,
                },
            )

    def perform_update(self, serializer):
        self._assert_no_tenant_mismatch()
        with transaction.atomic():
            pref = serializer.save(tenant_id=self.request.tenant_id)
            record_activity(
                tenant_id=self.request.tenant_id,
                actor_type=ActivityLog.ActorType.USER,
                actor_id=str(pref.id),
                action="preference.updated",
                description="ترجیحات ارتباطی مخاطب به‌روزرسانی شد.",
                correlation_id=getattr(self.request, "correlation_id", None),
                metadata={
                    "preference_id": str(pref.id),
                    "opted_out": pref.opted_out,
                },
            )


class PublicUnsubscribeByTokenView(APIView):
    """Public endpoint allowing a recipient to inspect or opt out via unsubscribe_token."""

    authentication_classes = []
    permission_classes = []

    def get(self, request, token: str):
        pref = NotificationPreference.unscoped.filter(
            unsubscribe_token=token.strip().upper()
        ).first()
        if pref is None:
            return Response(
                {"detail": "توکن لغو اشتراک یافت نشد."},
                status=status.HTTP_404_NOT_FOUND,
            )
        return Response(
            {
                "tenant_id": str(pref.tenant_id),
                "opted_out": pref.opted_out,
                "allow_sms": pref.allow_sms,
                "allow_email": pref.allow_email,
                "unsubscribe_token": pref.unsubscribe_token,
            }
        )

    def post(self, request, token: str):
        try:
            pref = unsubscribe_recipient(
                token=token,
                correlation_id=getattr(request, "correlation_id", None),
            )
        except PreferenceNotFoundError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_404_NOT_FOUND)

        return Response(
            {
                "detail": "لغو اشتراک پیام‌های اطلاع‌رسانی با موفقیت انجام شد.",
                "tenant_id": str(pref.tenant_id),
                "opted_out": pref.opted_out,
            },
            status=status.HTTP_200_OK,
        )


class PublicUnsubscribeView(APIView):
    """Public endpoint allowing opt-out by token or (tenant_id + phone/email)."""

    authentication_classes = []
    permission_classes = []

    def post(self, request):
        serializer = PublicUnsubscribeSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        try:
            pref = unsubscribe_recipient(
                token=data.get("token") or None,
                tenant_id=data.get("tenant_id"),
                recipient_phone=data.get("recipient_phone", ""),
                recipient_email=data.get("recipient_email", ""),
                customer_id=data.get("customer_id"),
                correlation_id=getattr(request, "correlation_id", None),
            )
        except PreferenceNotFoundError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_404_NOT_FOUND)
        except ValueError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)

        return Response(
            {
                "detail": "لغو اشتراک پیام‌های اطلاع‌رسانی با موفقیت انجام شد.",
                "preference_id": str(pref.id),
                "tenant_id": str(pref.tenant_id),
                "opted_out": pref.opted_out,
            },
            status=status.HTTP_200_OK,
        )
