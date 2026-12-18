"""DRF ViewSets and APIViews for retention-engine-service."""

from django.db import IntegrityError, transaction
from django.db.models import Count
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.context import get_current_correlation_id
from apps.core.models import ActivityLog, TenantSnapshot, record_activity
from apps.core.permissions import RequireValidTenant
from apps.retention.models import (
    Appointment,
    BroadcastCampaign,
    FollowUpSchedule,
    Patient,
    RetentionRule,
    Service,
)
from apps.retention.serializers import (
    AppointmentBookSerializer,
    AppointmentSerializer,
    AppointmentStatusUpdateSerializer,
    BroadcastCampaignCreateSerializer,
    BroadcastCampaignSerializer,
    FollowUpScheduleSerializer,
    PatientSerializer,
    PublicFollowUpConfirmSerializer,
    RegisterVisitSerializer,
    RetentionRuleSerializer,
    ReturnConversionSerializer,
    ServiceSerializer,
)
from apps.retention.services import (
    AlreadyConvertedError,
    FollowUpNotFoundError,
    PrepaymentRequiredError,
    SubscriptionInactiveError,
    book_appointment,
    compute_tenant_roi,
    confirm_followup_by_token,
    create_and_send_broadcast_campaign,
    get_campaign_audience_preview,
    mark_schedule_dropped,
    process_due_schedules,
    register_visit_schedules,
    update_appointment_status,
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

    @action(detail=True, methods=["post"], url_path="mark-dropped")
    def mark_dropped(self, request, pk=None):
        schedule = self.get_object()
        updated = mark_schedule_dropped(
            schedule,
            correlation_id=getattr(
                request, "correlation_id", get_current_correlation_id()
            ),
        )
        return Response(self.get_serializer(updated).data, status=status.HTTP_200_OK)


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


class ServiceViewSet(_TenantMutationMixin, viewsets.ModelViewSet):
    """Tenant-isolated CRUD for bookable clinic/business Services."""

    serializer_class = ServiceSerializer
    permission_classes = [RequireValidTenant]

    def get_queryset(self):
        return Service.objects.for_tenant(self.request.tenant_id)

    def perform_create(self, serializer):
        self._assert_no_tenant_mismatch()
        service = serializer.save(tenant_id=self.request.tenant_id)
        record_activity(
            tenant_id=self.request.tenant_id,
            actor_type=ActivityLog.ActorType.ADMIN,
            action="service.created",
            description=f"خدمت «{service.title}» تعریف شد.",
            correlation_id=getattr(self.request, "correlation_id", None),
            metadata={"service_id": str(service.id), "price": str(service.price)},
        )


class AppointmentViewSet(_TenantMutationMixin, viewsets.ReadOnlyModelViewSet):
    """Tenant-isolated Appointment list/retrieve, manual creation, and status transitions."""

    serializer_class = AppointmentSerializer
    permission_classes = [RequireValidTenant]

    def get_queryset(self):
        qs = Appointment.objects.for_tenant(self.request.tenant_id).select_related(
            "service"
        )
        status_filter = self.request.query_params.get("status")
        if status_filter:
            qs = qs.filter(status=status_filter)
        start_date = self.request.query_params.get("start_date")
        if start_date:
            qs = qs.filter(scheduled_at__gte=start_date)
        end_date = self.request.query_params.get("end_date")
        if end_date:
            qs = qs.filter(scheduled_at__lte=end_date)
        return qs.order_by("scheduled_at")

    def create(self, request):
        serializer = AppointmentBookSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        patient_phone = (data.get("patient_phone") or "").strip()
        if not patient_phone:
            return Response(
                {"detail": "شماره تماس مراجع (patient_phone) الزامی است."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        service = (
            Service.objects.for_tenant(request.tenant_id)
            .filter(id=data["service_id"])
            .first()
        )
        if service is None:
            return Response(
                {"detail": "سرویس انتخاب‌شده در این سازمان یافت نشد."},
                status=status.HTTP_404_NOT_FOUND,
            )

        try:
            appointment = book_appointment(
                tenant_id=request.tenant_id,
                service=service,
                patient_phone=patient_phone,
                patient_name=data["patient_name"].strip(),
                scheduled_at=data["scheduled_at"],
                prepayment_paid=data.get("prepayment_paid", False),
                payment_ref=data.get("payment_ref", "MANUAL-ADMIN"),
                discount_code=data.get("discount_code", ""),
                notes=data.get("notes", ""),
                skip_prepayment_check=True,
                correlation_id=getattr(request, "correlation_id", None),
            )
        except SubscriptionInactiveError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_403_FORBIDDEN)
        except ValueError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)

        return Response(
            AppointmentSerializer(appointment).data,
            status=status.HTTP_201_CREATED,
        )

    @action(detail=True, methods=["post"], url_path="status")
    def update_status(self, request, pk=None):
        appointment = self.get_object()
        serializer = AppointmentStatusUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        new_status = serializer.validated_data["status"]
        expire_days = serializer.validated_data.get("no_show_expire_days", 7)

        try:
            updated_appt, created_schedule = update_appointment_status(
                appointment=appointment,
                new_status=new_status,
                no_show_expire_days=expire_days,
                correlation_id=getattr(request, "correlation_id", None),
            )
        except SubscriptionInactiveError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_403_FORBIDDEN)

        return Response(
            {
                "appointment": AppointmentSerializer(updated_appt).data,
                "followup_schedule": (
                    FollowUpScheduleSerializer(created_schedule).data
                    if created_schedule is not None
                    else None
                ),
            },
            status=status.HTTP_200_OK,
        )


class AppointmentBookView(APIView):
    """Customer/public booking endpoint enforcing prepayment and subscription state."""

    authentication_classes = []
    permission_classes = []

    def post(self, request):
        serializer = AppointmentBookSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        tenant_id = getattr(request, "tenant_id", None) or data.get("tenant_id")
        if tenant_id is None:
            return Response(
                {"detail": "شناسه سازمان (tenant_id یا X-Tenant-ID) الزامی است."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        patient_phone = (
            request.headers.get("X-User-Phone", "").strip()
            or (data.get("patient_phone") or "").strip()
        )
        if not patient_phone:
            return Response(
                {"detail": "شماره تماس مراجع (patient_phone) الزامی است."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        service = (
            Service.unscoped.filter(id=data["service_id"], tenant_id=tenant_id)
            .first()
        )
        if service is None:
            return Response(
                {"detail": "سرویس انتخاب‌شده در این سازمان یافت نشد."},
                status=status.HTTP_404_NOT_FOUND,
            )

        try:
            appointment = book_appointment(
                tenant_id=tenant_id,
                service=service,
                patient_phone=patient_phone,
                patient_name=data["patient_name"].strip(),
                scheduled_at=data["scheduled_at"],
                prepayment_paid=data.get("prepayment_paid", False),
                payment_ref=data.get("payment_ref", ""),
                discount_code=data.get("discount_code", ""),
                notes=data.get("notes", ""),
                correlation_id=getattr(request, "correlation_id", None),
            )
        except SubscriptionInactiveError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_403_FORBIDDEN)
        except PrepaymentRequiredError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_402_PAYMENT_REQUIRED)
        except ValueError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)

        return Response(
            AppointmentSerializer(appointment).data,
            status=status.HTTP_201_CREATED,
        )


class MyAppointmentsView(APIView):
    """Customer view listing all appointments matching the authenticated phone."""

    authentication_classes = []
    permission_classes = []

    def get(self, request):
        phone = (
            request.headers.get("X-User-Phone", "").strip()
            or request.query_params.get("phone", "").strip()
        )
        if not phone:
            return Response(
                {"detail": "شماره تماس کاربر برای مشاهده نوبت‌ها الزامی است."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        qs = Appointment.unscoped.filter(patient_phone=phone).select_related("service")
        return Response(
            {
                "count": qs.count(),
                "results": AppointmentSerializer(qs, many=True).data,
            },
            status=status.HTTP_200_OK,
        )


class PublicTenantListView(APIView):
    """Public directory of active tenants synced via RabbitMQ TenantSnapshots."""

    authentication_classes = []
    permission_classes = []

    def get(self, request):
        snaps = TenantSnapshot.objects.filter(is_active=True).order_by("tenant_name")
        results = [
            {
                "tenant_id": str(s.tenant_id),
                "tenant_name": s.tenant_name,
                "slug": s.slug,
                "business_category": s.business_category,
                "requires_prepayment": s.requires_prepayment,
                "prepayment_amount": str(s.prepayment_amount),
                "subscription_status": s.subscription_status,
            }
            for s in snaps
        ]
        return Response({"count": len(results), "results": results}, status=status.HTTP_200_OK)


class PublicTenantServicesView(APIView):
    """Public list of active bookable services for a given tenant_id."""

    authentication_classes = []
    permission_classes = []

    def get(self, request, tenant_id):
        qs = Service.unscoped.filter(tenant_id=tenant_id, is_active=True)
        return Response(
            {"count": qs.count(), "results": ServiceSerializer(qs, many=True).data},
            status=status.HTTP_200_OK,
        )


class BroadcastCampaignViewSet(viewsets.GenericViewSet):
    """Tenant-isolated broadcast discount campaign management & audience preview."""

    serializer_class = BroadcastCampaignSerializer
    permission_classes = [RequireValidTenant]

    def get_queryset(self):
        return BroadcastCampaign.objects.for_tenant(self.request.tenant_id)

    def list(self, request):
        campaigns = list(self.get_queryset())
        codes = [c.discount_code for c in campaigns if c.discount_code]
        counts_by_code: dict[str, int] = {}
        if codes:
            rows = (
                Appointment.objects.for_tenant(request.tenant_id)
                .filter(discount_code__in=codes)
                .exclude(status=Appointment.Status.CANCELLED)
                .values("discount_code")
                .annotate(total=Count("id"))
            )
            counts_by_code = {r["discount_code"]: r["total"] for r in rows}

        for campaign in campaigns:
            campaign.bookings_count = counts_by_code.get(campaign.discount_code, 0)

        serializer = self.get_serializer(campaigns, many=True)
        return Response(
            {"count": len(campaigns), "results": serializer.data},
            status=status.HTTP_200_OK,
        )

    def create(self, request):
        serializer = BroadcastCampaignCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        try:
            campaign = create_and_send_broadcast_campaign(
                tenant_id=request.tenant_id,
                title=data["title"],
                discount_percent=data["discount_percent"],
                discount_code=data.get("discount_code", ""),
                message_template=data["message_template"],
                expires_at=data.get("expires_at"),
                duration_days=data.get("duration_days", 7),
                correlation_id=getattr(request, "correlation_id", None),
            )
        except SubscriptionInactiveError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_403_FORBIDDEN)
        except IntegrityError:
            return Response(
                {"detail": "این کد تخفیف قبلاً در کمپین‌های سازمان استفاده شده است."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        campaign.bookings_count = 0
        return Response(
            self.get_serializer(campaign).data,
            status=status.HTTP_201_CREATED,
        )

    @action(detail=False, methods=["get"], url_path="audience-preview")
    def audience_preview(self, request):
        preview = get_campaign_audience_preview(request.tenant_id)
        return Response(preview, status=status.HTTP_200_OK)
