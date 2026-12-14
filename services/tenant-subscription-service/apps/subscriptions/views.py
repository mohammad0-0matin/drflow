"""DRF ViewSets for SubscriptionPlan and tenant-isolated Subscriptions."""

from django.db import transaction
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response

from apps.core.context import get_current_correlation_id
from apps.core.models import ActivityLog, record_activity
from apps.core.permissions import RequireValidTenant
from apps.events.contracts import (
    SUBSCRIPTION_ACTIVATED,
    SUBSCRIPTION_SUSPENDED,
    build_subscription_activated_payload,
    build_subscription_suspended_payload,
)
from apps.events.publisher import publish_event
from apps.subscriptions.models import Subscription, SubscriptionPlan
from apps.subscriptions.serializers import (
    SubscriptionActivateSerializer,
    SubscriptionPlanSerializer,
    SubscriptionSerializer,
    SubscriptionSuspendSerializer,
)


class SubscriptionPlanViewSet(viewsets.ModelViewSet):
    """Platform catalog of SaaS subscription plans."""

    queryset = SubscriptionPlan.objects.all()
    serializer_class = SubscriptionPlanSerializer


class SubscriptionViewSet(viewsets.ModelViewSet):
    """Tenant-isolated CRUD + lifecycle actions (activate / suspend) for Subscriptions."""

    serializer_class = SubscriptionSerializer
    permission_classes = [RequireValidTenant]

    def get_queryset(self):
        return Subscription.objects.for_tenant(self.request.tenant_id).select_related("plan")

    def _assert_no_tenant_mismatch(self):
        body_tenant = self.request.data.get("tenant_id")
        if body_tenant is not None and str(body_tenant) != str(self.request.tenant_id):
            raise PermissionDenied("ارسال tenant_id مغایر با هدر X-Tenant-ID مجاز نیست.")

    def perform_create(self, serializer):
        self._assert_no_tenant_mismatch()
        tenant_id = self.request.tenant_id
        correlation_id = getattr(
            self.request, "correlation_id", get_current_correlation_id()
        )
        with transaction.atomic():
            sub = serializer.save(tenant_id=tenant_id)
            record_activity(
                tenant_id=tenant_id,
                actor_type=ActivityLog.ActorType.ADMIN,
                action="subscription.created",
                description=f"اشتراک با پلن «{sub.plan.name}» ({sub.status}) ثبت شد.",
                correlation_id=correlation_id,
                metadata={"subscription_id": str(sub.id), "plan_code": sub.plan.code, "status": sub.status},
            )
            if sub.status == Subscription.Status.ACTIVE:
                payload = build_subscription_activated_payload(sub)
                transaction.on_commit(
                    lambda: publish_event(
                        event_type=SUBSCRIPTION_ACTIVATED,
                        tenant_id=tenant_id,
                        payload=payload,
                        correlation_id=correlation_id,
                    )
                )

    @action(detail=False, methods=["get"], url_path="current")
    def current(self, request):
        sub = (
            self.get_queryset()
            .filter(status__in=[Subscription.Status.ACTIVE, Subscription.Status.TRIAL])
            .order_by("-starts_at")
            .first()
        )
        if sub is None:
            return Response(
                {"detail": "اشتراک فعالی برای این مستأجر یافت نشد."},
                status=status.HTTP_404_NOT_FOUND,
            )
        return Response(self.get_serializer(sub).data)

    @action(detail=True, methods=["post"], url_path="activate")
    def activate(self, request, pk=None):
        self._assert_no_tenant_mismatch()
        sub = self.get_object()
        action_serializer = SubscriptionActivateSerializer(data=request.data)
        action_serializer.is_valid(raise_exception=True)
        duration_days = action_serializer.validated_data.get("duration_days")
        correlation_id = getattr(
            request, "correlation_id", get_current_correlation_id()
        )

        with transaction.atomic():
            sub.activate(duration_days=duration_days)
            record_activity(
                tenant_id=sub.tenant_id,
                actor_type=ActivityLog.ActorType.ADMIN,
                action="subscription.activated",
                description=f"اشتراک پلن «{sub.plan.name}» فعال شد.",
                correlation_id=correlation_id,
                metadata={
                    "subscription_id": str(sub.id),
                    "plan_code": sub.plan.code,
                    "ends_at": sub.ends_at.isoformat(),
                },
            )
            payload = build_subscription_activated_payload(sub)
            transaction.on_commit(
                lambda: publish_event(
                    event_type=SUBSCRIPTION_ACTIVATED,
                    tenant_id=sub.tenant_id,
                    payload=payload,
                    correlation_id=correlation_id,
                )
            )

        return Response(self.get_serializer(sub).data, status=status.HTTP_200_OK)

    @action(detail=True, methods=["post"], url_path="suspend")
    def suspend(self, request, pk=None):
        self._assert_no_tenant_mismatch()
        sub = self.get_object()
        action_serializer = SubscriptionSuspendSerializer(data=request.data)
        action_serializer.is_valid(raise_exception=True)
        reason = action_serializer.validated_data.get("reason", "admin_suspended")
        correlation_id = getattr(
            request, "correlation_id", get_current_correlation_id()
        )

        with transaction.atomic():
            sub.suspend()
            record_activity(
                tenant_id=sub.tenant_id,
                actor_type=ActivityLog.ActorType.ADMIN,
                action="subscription.suspended",
                description=f"اشتراک پلن «{sub.plan.name}» تعلیق شد. علت: {reason}",
                correlation_id=correlation_id,
                metadata={
                    "subscription_id": str(sub.id),
                    "plan_code": sub.plan.code,
                    "reason": reason,
                },
            )
            payload = build_subscription_suspended_payload(sub, reason=reason)
            transaction.on_commit(
                lambda: publish_event(
                    event_type=SUBSCRIPTION_SUSPENDED,
                    tenant_id=sub.tenant_id,
                    payload=payload,
                    correlation_id=correlation_id,
                )
            )

        return Response(self.get_serializer(sub).data, status=status.HTTP_200_OK)
