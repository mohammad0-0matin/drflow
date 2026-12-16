"""DRF ViewSets for SubscriptionPlan and tenant-isolated Subscriptions."""

from django.db import transaction
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response
from rest_framework.views import APIView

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

    def get_queryset(self):
        if not SubscriptionPlan.objects.exists():
            SubscriptionPlan.objects.get_or_create(
                code="starter",
                defaults={
                    "name": "پلن پایه کلینیک",
                    "monthly_price": "950000.00",
                    "message_quota": 1000,
                    "max_users": 3,
                    "max_customers": 500,
                    "features_json": {"sms": True, "roi_analytics": True},
                    "is_active": True,
                },
            )
            SubscriptionPlan.objects.get_or_create(
                code="pro_monthly",
                defaults={
                    "name": "پلن حرفه‌ای رشد",
                    "monthly_price": "2400000.00",
                    "message_quota": 10000,
                    "max_users": 15,
                    "max_customers": 5000,
                    "features_json": {
                        "sms": True,
                        "email": True,
                        "roi_analytics": True,
                        "auto_recall": True,
                    },
                    "is_active": True,
                },
            )
        return SubscriptionPlan.objects.all()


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


class SimulatePaymentView(APIView):
    """Simulate payment gateway result (success | failed) for subscriptions or prepayments."""

    authentication_classes = []
    permission_classes = []

    def post(self, request):
        from datetime import timedelta
        from django.utils import timezone
        from apps.subscriptions.models import PaymentTransaction
        from apps.subscriptions.serializers import (
            PaymentTransactionSerializer,
            SimulatePaymentSerializer,
        )
        from apps.tenants.models import Tenant

        serializer = SimulatePaymentSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        tenant_id = getattr(request, "tenant_id", None) or data.get("tenant_id")
        if tenant_id is None:
            return Response(
                {"detail": "شناسه مستأجر (X-Tenant-ID یا tenant_id) الزامی است."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        tenant = Tenant.objects.filter(id=tenant_id, is_active=True).first()
        if tenant is None:
            return Response(
                {"detail": "سازمان انتخاب‌شده یافت نشد یا غیرفعال است."},
                status=status.HTTP_404_NOT_FOUND,
            )

        tx_type = data["transaction_type"]
        sim_status = data["status"]
        amount = data["amount"]
        correlation_id = getattr(
            request, "correlation_id", get_current_correlation_id()
        )

        sub = None
        selected_plan = None
        is_renewal_on_existing = False
        duration_days = data.get("duration_days", 30)

        if tx_type == PaymentTransaction.TransactionType.SUBSCRIPTION:
            if data.get("subscription_id"):
                sub = (
                    Subscription.unscoped.filter(
                        id=data["subscription_id"], tenant_id=tenant.id
                    )
                    .select_related("plan")
                    .first()
                )
            elif data.get("plan_id"):
                selected_plan = SubscriptionPlan.objects.filter(
                    id=data["plan_id"], is_active=True
                ).first()
                if selected_plan is None:
                    return Response(
                        {"detail": "پلن انتخاب‌شده یافت نشد یا غیرفعال است."},
                        status=status.HTTP_404_NOT_FOUND,
                    )
                if amount == 0:
                    amount = selected_plan.monthly_price

                now = timezone.now()
                existing_active = (
                    Subscription.unscoped.filter(
                        tenant_id=tenant.id,
                        status__in=[
                            Subscription.Status.ACTIVE,
                            Subscription.Status.TRIAL,
                        ],
                        ends_at__gt=now,
                    )
                    .select_related("plan")
                    .order_by("-ends_at")
                    .first()
                )
                if existing_active is not None:
                    sub = existing_active
                    is_renewal_on_existing = True
                else:
                    sub = Subscription.unscoped.create(
                        tenant_id=tenant.id,
                        plan=selected_plan,
                        status=Subscription.Status.TRIAL,
                        starts_at=now,
                        ends_at=now + timedelta(days=duration_days),
                    )
            else:
                sub = (
                    Subscription.unscoped.filter(tenant_id=tenant.id)
                    .select_related("plan")
                    .order_by("-starts_at")
                    .first()
                )

            if sub is None:
                return Response(
                    {"detail": "اشتراک یا پلنی برای پرداخت یافت نشد."},
                    status=status.HTTP_404_NOT_FOUND,
                )

        with transaction.atomic():
            tx = PaymentTransaction.unscoped.create(
                tenant_id=tenant.id,
                transaction_type=tx_type,
                subscription=sub,
                reference_id=data.get("reference_id", ""),
                amount=amount,
                status=sim_status,
                metadata_json={"simulated": True},
            )

            if (
                tx_type == PaymentTransaction.TransactionType.SUBSCRIPTION
                and sim_status == PaymentTransaction.Status.SUCCESS
                and sub is not None
            ):
                if is_renewal_on_existing and selected_plan is not None:
                    sub.renew_or_upgrade(
                        new_plan=selected_plan, duration_days=duration_days
                    )
                else:
                    sub.activate(duration_days=duration_days)
                payload = build_subscription_activated_payload(sub)
                transaction.on_commit(
                    lambda: publish_event(
                        event_type=SUBSCRIPTION_ACTIVATED,
                        tenant_id=tenant.id,
                        payload=payload,
                        correlation_id=correlation_id,
                    )
                )

            record_activity(
                tenant_id=tenant.id,
                actor_type=ActivityLog.ActorType.USER,
                action=f"payment.{sim_status}",
                description=f"تراکنش شبیه‌سازی‌شده ({tx_type}) با وضعیت {sim_status} ثبت شد.",
                correlation_id=correlation_id,
                metadata={
                    "transaction_id": str(tx.id),
                    "gateway_ref": tx.gateway_ref,
                    "amount": str(tx.amount),
                    "transaction_type": tx_type,
                },
            )

        response_payload = {
            "transaction": PaymentTransactionSerializer(tx).data,
            "subscription": SubscriptionSerializer(sub).data if sub is not None else None,
        }
        return Response(response_payload, status=status.HTTP_201_CREATED)
