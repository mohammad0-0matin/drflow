"""DRF ViewSets for Tenants and TenantUsers."""

from django.db import transaction
from rest_framework import viewsets
from rest_framework.exceptions import PermissionDenied, ValidationError

from apps.core.context import get_current_correlation_id
from apps.core.models import ActivityLog, record_activity
from apps.core.permissions import RequireValidTenant
from apps.events.contracts import TENANT_CREATED, build_tenant_created_payload
from apps.events.publisher import publish_event
from apps.subscriptions.models import Subscription
from apps.tenants.models import Tenant, TenantUser
from apps.tenants.serializers import TenantSerializer, TenantUserSerializer


class TenantViewSet(viewsets.ModelViewSet):
    """Platform-level CRUD for managing Tenant organizations."""

    queryset = Tenant.objects.all()
    serializer_class = TenantSerializer

    def perform_create(self, serializer):
        correlation_id = getattr(
            self.request, "correlation_id", get_current_correlation_id()
        )
        with transaction.atomic():
            tenant = serializer.save()
            record_activity(
                tenant_id=tenant.id,
                actor_type=ActivityLog.ActorType.ADMIN,
                action="tenant.created",
                description=f"سازمان «{tenant.name}» ایجاد شد.",
                correlation_id=correlation_id,
                metadata={"slug": tenant.slug, "locale": tenant.locale},
            )
            payload = build_tenant_created_payload(tenant)
            transaction.on_commit(
                lambda: publish_event(
                    event_type=TENANT_CREATED,
                    tenant_id=tenant.id,
                    payload=payload,
                    correlation_id=correlation_id,
                )
            )

    def perform_update(self, serializer):
        with transaction.atomic():
            tenant = serializer.save()
            record_activity(
                tenant_id=tenant.id,
                actor_type=ActivityLog.ActorType.ADMIN,
                action="tenant.updated",
                description=f"اطلاعات سازمان «{tenant.name}» به‌روزرسانی شد.",
                correlation_id=getattr(self.request, "correlation_id", None),
                metadata={"is_active": tenant.is_active},
            )


class TenantUserViewSet(viewsets.ModelViewSet):
    """Tenant-isolated CRUD for TenantUsers (enforces X-Tenant-ID)."""

    serializer_class = TenantUserSerializer
    permission_classes = [RequireValidTenant]

    def get_queryset(self):
        return TenantUser.objects.for_tenant(self.request.tenant_id)

    def _assert_no_tenant_mismatch(self):
        body_tenant = self.request.data.get("tenant_id")
        if body_tenant is not None and str(body_tenant) != str(self.request.tenant_id):
            raise PermissionDenied("ارسال tenant_id مغایر با هدر X-Tenant-ID مجاز نیست.")

    def _check_max_users_quota(self, tenant_id):
        sub = (
            Subscription.objects.for_tenant(tenant_id)
            .select_related("plan")
            .filter(status__in=[Subscription.Status.ACTIVE, Subscription.Status.TRIAL])
            .order_by("-starts_at")
            .first()
        )
        if sub is not None:
            active_count = TenantUser.objects.for_tenant(tenant_id).filter(
                is_active=True
            ).count()
            if active_count >= sub.plan.max_users:
                raise ValidationError(
                    f"سقف مجاز کاربران پلن فعلی ({sub.plan.max_users} کاربر) تکمیل شده است."
                )

    def perform_create(self, serializer):
        self._assert_no_tenant_mismatch()
        tenant_id = self.request.tenant_id
        self._check_max_users_quota(tenant_id)

        with transaction.atomic():
            user = serializer.save(tenant_id=tenant_id)
            record_activity(
                tenant_id=tenant_id,
                actor_type=ActivityLog.ActorType.ADMIN,
                actor_id=str(user.id),
                action="tenant_user.created",
                description=f"کاربر «{user.full_name}» با نقش {user.role} اضافه شد.",
                correlation_id=getattr(self.request, "correlation_id", None),
                metadata={"user_id": str(user.id), "role": user.role},
            )

    def perform_update(self, serializer):
        self._assert_no_tenant_mismatch()
        with transaction.atomic():
            user = serializer.save(tenant_id=self.request.tenant_id)
            record_activity(
                tenant_id=self.request.tenant_id,
                actor_type=ActivityLog.ActorType.ADMIN,
                actor_id=str(user.id),
                action="tenant_user.updated",
                description=f"اطلاعات کاربر «{user.full_name}» به‌روزرسانی شد.",
                correlation_id=getattr(self.request, "correlation_id", None),
                metadata={"user_id": str(user.id), "role": user.role, "is_active": user.is_active},
            )

    def perform_destroy(self, instance):
        tenant_id = self.request.tenant_id
        user_id = str(instance.id)
        full_name = instance.full_name
        with transaction.atomic():
            instance.delete()
            record_activity(
                tenant_id=tenant_id,
                actor_type=ActivityLog.ActorType.ADMIN,
                actor_id=user_id,
                action="tenant_user.deleted",
                description=f"کاربر «{full_name}» حذف شد.",
                correlation_id=getattr(self.request, "correlation_id", None),
                metadata={"user_id": user_id},
            )
