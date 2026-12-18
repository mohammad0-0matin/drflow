"""DRF ViewSets for Tenants and TenantUsers."""

from django.db import transaction
from django.db.models import Q
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response

from apps.accounts.jwt_utils import (
    get_authenticated_user,
    get_optional_authenticated_user,
    issue_access_token,
)
from apps.accounts.models import User
from apps.accounts.serializers import UserProfileSerializer
from apps.core.context import get_current_correlation_id
from apps.core.models import ActivityLog, record_activity
from apps.core.permissions import RequireValidTenant
from apps.events.contracts import (
    TENANT_CREATED,
    TENANT_UPDATED,
    build_tenant_created_payload,
)
from apps.events.publisher import publish_event
from apps.subscriptions.models import Subscription
from apps.tenants.models import Tenant, TenantUser
from apps.tenants.serializers import TenantSerializer, TenantUserSerializer


class TenantViewSet(viewsets.ModelViewSet):
    """Tenant CRUD, multi-clinic ownership (1 user -> N clinics), and /my/."""

    queryset = Tenant.objects.all()
    serializer_class = TenantSerializer

    def create(self, request, *args, **kwargs):
        auth_user = get_optional_authenticated_user(request)
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        correlation_id = getattr(
            self.request, "correlation_id", get_current_correlation_id()
        )
        with transaction.atomic():
            owner_phone = (request.data.get("owner_phone") or "").strip()
            if auth_user is not None and auth_user.is_platform_admin:
                if owner_phone:
                    owner, _ = User.objects.get_or_create(
                        phone=owner_phone,
                        defaults={
                            "full_name": f"مدیر {serializer.validated_data.get('name', '').strip()}".strip(),
                            "is_platform_admin": False,
                        },
                    )
                else:
                    owner = None
            else:
                owner = auth_user

            tenant = serializer.save(owner=owner)
            if owner is not None and owner.tenant_id is None:
                owner.tenant = tenant
                owner.save(update_fields=["tenant", "updated_at"])

            record_activity(
                tenant_id=tenant.id,
                actor_type=(
                    ActivityLog.ActorType.USER
                    if auth_user is not None and not auth_user.is_platform_admin
                    else ActivityLog.ActorType.ADMIN
                ),
                actor_id=str(auth_user.id) if auth_user is not None else "",
                action="tenant.created",
                description=f"سازمان «{tenant.name}» ایجاد شد.",
                correlation_id=correlation_id,
                metadata={
                    "slug": tenant.slug,
                    "locale": tenant.locale,
                    "owner_phone": owner.phone if owner else "",
                },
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

        response_data = dict(self.get_serializer(tenant).data)
        if auth_user is not None:
            response_data["access_token"] = issue_access_token(auth_user)
            response_data["token_type"] = "bearer"
            response_data["user"] = UserProfileSerializer(auth_user).data

        headers = self.get_success_headers(serializer.data)
        return Response(response_data, status=status.HTTP_201_CREATED, headers=headers)

    @action(detail=False, methods=["get", "patch"], url_path="my")
    def my(self, request):
        """List all clinics owned by the authenticated user, or update one of their clinics."""
        user = get_authenticated_user(request)
        owned_qs = Tenant.objects.filter(
            Q(owner=user) | Q(id=user.tenant_id)
        ).distinct()

        if request.method == "PATCH":
            target_id = (
                request.data.get("tenant_id")
                or request.headers.get("X-Tenant-ID")
                or user.tenant_id
            )
            target_clinic = (
                owned_qs.filter(id=target_id).first() if target_id else None
            )
            if target_clinic is None:
                return Response(
                    {"detail": "کلینیک مورد نظر یافت نشد یا متعلق به شما نیست."},
                    status=status.HTTP_404_NOT_FOUND,
                )

            serializer = self.get_serializer(
                target_clinic, data=request.data, partial=True
            )
            serializer.is_valid(raise_exception=True)
            correlation_id = getattr(
                request, "correlation_id", get_current_correlation_id()
            )
            with transaction.atomic():
                tenant = serializer.save()
                record_activity(
                    tenant_id=tenant.id,
                    actor_type=ActivityLog.ActorType.USER,
                    actor_id=str(user.id),
                    action="tenant.updated",
                    description=f"تنظیمات سازمان «{tenant.name}» به‌روزرسانی شد.",
                    correlation_id=correlation_id,
                    metadata={
                        "requires_prepayment": tenant.requires_prepayment,
                        "prepayment_amount": str(tenant.prepayment_amount),
                    },
                )
                payload = build_tenant_created_payload(tenant)
                transaction.on_commit(
                    lambda: publish_event(
                        event_type=TENANT_UPDATED,
                        tenant_id=tenant.id,
                        payload=payload,
                        correlation_id=correlation_id,
                    )
                )
            return Response(self.get_serializer(tenant).data, status=status.HTTP_200_OK)

        clinics = list(owned_qs)
        return Response(
            {
                "count": len(clinics),
                "results": self.get_serializer(clinics, many=True).data,
                "active_tenant_id": str(user.tenant_id) if user.tenant_id else None,
            },
            status=status.HTTP_200_OK,
        )

    def perform_update(self, serializer):
        correlation_id = getattr(
            self.request, "correlation_id", get_current_correlation_id()
        )
        with transaction.atomic():
            tenant = serializer.save()
            record_activity(
                tenant_id=tenant.id,
                actor_type=ActivityLog.ActorType.ADMIN,
                action="tenant.updated",
                description=f"اطلاعات سازمان «{tenant.name}» به‌روزرسانی شد.",
                correlation_id=correlation_id,
                metadata={"is_active": tenant.is_active},
            )
            payload = build_tenant_created_payload(tenant)
            transaction.on_commit(
                lambda: publish_event(
                    event_type=TENANT_UPDATED,
                    tenant_id=tenant.id,
                    payload=payload,
                    correlation_id=correlation_id,
                )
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
