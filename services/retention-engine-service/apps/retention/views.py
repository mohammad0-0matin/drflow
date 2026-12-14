"""DRF ViewSets and APIViews for retention-engine-service."""

from django.db import transaction
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.context import get_current_correlation_id
from apps.core.models import ActivityLog, TenantSnapshot, record_activity
from apps.core.permissions import RequireValidTenant
from apps.retention.models import FollowUpSchedule, Patient, RetentionRule
from apps.retention.serializers import (
    FollowUpScheduleSerializer,
    PatientSerializer,
    PublicFollowUpConfirmSerializer,
    RegisterVisitSerializer,
    RetentionRuleSerializer,
    ReturnConversionSerializer,
)
from apps.retention.services import (
    AlreadyConvertedError,
    FollowUpNotFoundError,
    SubscriptionInactiveError,
    compute_tenant_roi,
    confirm_followup_by_token,
    process_due_schedules,
    register_visit_schedules,
)


class _TenantMutationMixin:
    def _assert_no_tenant_mismatch(self):
        body_tenant = self.request.data.get("tenant_id")
        if body_tenant is not None and str(body_tenant) != str(self.request.tenant_id):
            raise PermissionDenied("ارسال tenant_id مغایر با هدر X-Tenant-ID مجاز نیست.")


class PatientViewSet(_TenantMutationMixin, viewsets.ModelViewSet):
    """Tenant-isolated CRUD for Patients."""

    serializer_class = PatientSerializer
    permission_classes = [RequireValidTenant]

    def get_queryset(self):
        return Patient.objects.for_tenant(self.request.tenant_id)

    def perform_create(self, serializer):
        self._assert_no_tenant_mismatch()
        tenant_id = self.request.tenant_id
        with transaction.atomic():
            patient = serializer.save(tenant_id=tenant_id)
            record_activity(
                tenant_id=tenant_id,
                actor_type=ActivityLog.ActorType.USER,
                actor_id=str(patient.id),
                action="patient.created",
                description=f"پرونده بیمار «{patient.full_name}» ثبت شد.",
                correlation_id=getattr(self.request, "correlation_id", None),
                metadata={"patient_id": str(patient.id), "phone": patient.phone},
            )

    def perform_update(self, serializer):
        self._assert_no_tenant_mismatch()
        with transaction.atomic():
            patient = serializer.save(tenant_id=self.request.tenant_id)
            record_activity(
                tenant_id=self.request.tenant_id,
                actor_type=ActivityLog.ActorType.USER,
                actor_id=str(patient.id),
                action="patient.updated",
                description=f"اطلاعات بیمار «{patient.full_name}» به‌روزرسانی شد.",
                correlation_id=getattr(self.request, "correlation_id", None),
                metadata={"patient_id": str(patient.id), "opted_out": patient.opted_out},
            )

    @action(detail=True, methods=["post"], url_path="opt-out")
    def opt_out(self, request, pk=None):
        patient = self.get_object()
        with transaction.atomic():
            patient.opted_out = True
            patient.save(update_fields=["opted_out", "updated_at"])
            cancelled_count = FollowUpSchedule.objects.for_tenant(
                request.tenant_id
            ).filter(
                patient=patient,
                status__in=[
                    FollowUpSchedule.Status.PENDING,
                    FollowUpSchedule.Status.QUEUED,
                    FollowUpSchedule.Status.PAUSED,
                ],
            ).update(status=FollowUpSchedule.Status.CANCELLED)

            record_activity(
                tenant_id=request.tenant_id,
                actor_type=ActivityLog.ActorType.USER,
                actor_id=str(patient.id),
                action="patient.opted_out",
                description=f"درخواست عدم ارسال پیام برای «{patient.full_name}» ثبت شد.",
                correlation_id=getattr(request, "correlation_id", None),
                metadata={"cancelled_schedules": cancelled_count},
            )
        return Response(self.get_serializer(patient).data)


class RetentionRuleViewSet(_TenantMutationMixin, viewsets.ModelViewSet):
    """Tenant-isolated CRUD for RetentionRules."""

    serializer_class = RetentionRuleSerializer
    permission_classes = [RequireValidTenant]

    def get_queryset(self):
        return RetentionRule.objects.for_tenant(self.request.tenant_id)

    def perform_create(self, serializer):
        self._assert_no_tenant_mismatch()
        tenant_id = self.request.tenant_id
        with transaction.atomic():
            rule = serializer.save(tenant_id=tenant_id)
            record_activity(
                tenant_id=tenant_id,
                actor_type=ActivityLog.ActorType.ADMIN,
                actor_id=str(rule.id),
                action="retention_rule.created",
                description=f"قانون بازگشت «{rule.title}» (+{rule.trigger_after_days} روز) ایجاد شد.",
                correlation_id=getattr(self.request, "correlation_id", None),
                metadata={
                    "rule_id": str(rule.id),
                    "category": rule.category,
                    "trigger_after_days": rule.trigger_after_days,
                },
            )

    def perform_update(self, serializer):
        self._assert_no_tenant_mismatch()
        with transaction.atomic():
            rule = serializer.save(tenant_id=self.request.tenant_id)
            record_activity(
                tenant_id=self.request.tenant_id,
                actor_type=ActivityLog.ActorType.ADMIN,
                actor_id=str(rule.id),
                action="retention_rule.updated",
                description=f"قانون بازگشت «{rule.title}» به‌روزرسانی شد.",
                correlation_id=getattr(self.request, "correlation_id", None),
                metadata={"rule_id": str(rule.id), "is_active": rule.is_active},
            )


class FollowUpScheduleViewSet(_TenantMutationMixin, viewsets.ModelViewSet):
    """Tenant-isolated CRUD + visit registration and due processing for FollowUpSchedules."""

    serializer_class = FollowUpScheduleSerializer
    permission_classes = [RequireValidTenant]

    def get_queryset(self):
        qs = FollowUpSchedule.objects.for_tenant(self.request.tenant_id).select_related(
            "patient", "rule"
        )
        status_filter = self.request.query_params.get("status")
        if status_filter:
            qs = qs.filter(status=status_filter)
        return qs

    def perform_create(self, serializer):
        self._assert_no_tenant_mismatch()
        schedule = serializer.save(tenant_id=self.request.tenant_id)
        record_activity(
            tenant_id=self.request.tenant_id,
            actor_type=ActivityLog.ActorType.USER,
            action="schedule.created",
            description=f"زمان‌بندی پیگیری با کد {schedule.token_code} ایجاد شد.",
            correlation_id=getattr(self.request, "correlation_id", None),
            metadata={"schedule_id": str(schedule.id), "token_code": schedule.token_code},
        )

    @action(detail=False, methods=["post"], url_path="register-visit")
    def register_visit(self, request):
        return _handle_register_visit(request)

    @action(detail=False, methods=["post"], url_path="process-due")
    def process_due(self, request):
        try:
            result = process_due_schedules(
                tenant_id=request.tenant_id,
                correlation_id=getattr(
                    request, "correlation_id", get_current_correlation_id()
                ),
                raise_on_suspended=True,
            )
        except SubscriptionInactiveError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_403_FORBIDDEN)
        return Response(result, status=status.HTTP_200_OK)


class RegisterVisitView(APIView):
    """Register a patient visit and generate FollowUpSchedule(s) from active RetentionRules."""

    permission_classes = [RequireValidTenant]

    def post(self, request):
        return _handle_register_visit(request)


def _handle_register_visit(request):
    serializer = RegisterVisitSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    data = serializer.validated_data

    patient = Patient.objects.for_tenant(request.tenant_id).filter(
        id=data["patient_id"]
    ).first()
    if patient is None:
        return Response(
            {"detail": "بیمار مورد نظر در این سازمان یافت نشد."},
            status=status.HTTP_404_NOT_FOUND,
        )

    rule = None
    if data.get("rule_id"):
        rule = RetentionRule.objects.for_tenant(request.tenant_id).filter(
            id=data["rule_id"]
        ).first()
        if rule is None:
            return Response(
                {"detail": "قانون بازگشت مورد نظر در این سازمان یافت نشد."},
                status=status.HTTP_404_NOT_FOUND,
            )

    try:
        schedules = register_visit_schedules(
            tenant_id=request.tenant_id,
            patient=patient,
            rule=rule,
            visit_date=data.get("visit_date"),
            correlation_id=getattr(request, "correlation_id", None),
        )
    except SubscriptionInactiveError as exc:
        return Response({"detail": str(exc)}, status=status.HTTP_403_FORBIDDEN)
    except PermissionError as exc:
        return Response({"detail": str(exc)}, status=status.HTTP_403_FORBIDDEN)
    except ValueError as exc:
        raise ValidationError({"detail": str(exc)})

    return Response(
        {
            "created_count": len(schedules),
            "schedules": FollowUpScheduleSerializer(schedules, many=True).data,
        },
        status=status.HTTP_201_CREATED,
    )


class PublicFollowUpDetailView(APIView):
    """Public quick-access endpoint using unique token_code (no login required)."""

    authentication_classes = []
    permission_classes = []

    def get(self, request, token_code: str):
        schedule = (
            FollowUpSchedule.unscoped.select_related("patient", "rule")
            .filter(token_code=token_code.strip().upper())
            .first()
        )
        if schedule is None:
            return Response(
                {"detail": "یادآور با این کد پیگیری یافت نشد."},
                status=status.HTTP_404_NOT_FOUND,
            )

        snap = TenantSnapshot.objects.filter(tenant_id=schedule.tenant_id).first()
        return Response(
            {
                "schedule_id": str(schedule.id),
                "tenant_id": str(schedule.tenant_id),
                "clinic_name": snap.tenant_name if snap and snap.tenant_name else "کلینیک",
                "patient_name": schedule.patient.full_name,
                "rule_title": schedule.rule.title,
                "category": schedule.rule.category,
                "scheduled_for": schedule.scheduled_for,
                "status": schedule.status,
                "token_code": schedule.token_code,
                "discount_code": schedule.discount_code,
                "converted": schedule.status == FollowUpSchedule.Status.CONVERTED,
            },
            status=status.HTTP_200_OK,
        )


class PublicFollowUpConfirmView(APIView):
    """Public conversion endpoint converting a token_code follow-up into ReturnConversion."""

    authentication_classes = []
    permission_classes = []

    def post(self, request, token_code: str):
        serializer = PublicFollowUpConfirmSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        try:
            conversion = confirm_followup_by_token(
                token_code=token_code,
                revenue_amount=data.get("revenue_amount", 0),
                cost_amount=data.get("cost_amount"),
                notes=data.get("notes", ""),
                correlation_id=getattr(request, "correlation_id", None),
            )
        except FollowUpNotFoundError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_404_NOT_FOUND)
        except AlreadyConvertedError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_409_CONFLICT)
        except ValueError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)

        return Response(
            {
                "detail": "درخواست بازگشت شما با موفقیت ثبت شد.",
                "conversion": ReturnConversionSerializer(conversion).data,
            },
            status=status.HTTP_201_CREATED,
        )


class ROIAnalyticsView(APIView):
    """Returns retention conversion rate and financial ROI scoped to X-Tenant-ID."""

    permission_classes = [RequireValidTenant]

    def get(self, request):
        metrics = compute_tenant_roi(request.tenant_id)
        return Response(metrics, status=status.HTTP_200_OK)
