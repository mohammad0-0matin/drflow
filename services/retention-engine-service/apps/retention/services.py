"""Domain services for visit registration, due schedule processing, token conversion, and ROI."""

from datetime import timedelta
from decimal import Decimal
import uuid
from django.db import transaction
from django.db.models import Count, Sum
from django.utils import timezone

from apps.core.context import get_current_correlation_id
from apps.core.models import ActivityLog, TenantSnapshot, record_activity
from apps.core.permissions import is_subscription_operational
from apps.events.contracts import (
    CAMPAIGN_BROADCAST_DUE,
    RETENTION_CONVERSION_RECORDED,
    RETENTION_REMINDER_DUE,
    build_campaign_broadcast_due_payload,
    build_conversion_recorded_payload,
    build_reminder_due_payload,
)
from apps.events.publisher import publish_event
from apps.retention.models import (
    Appointment,
    BroadcastCampaign,
    FollowUpSchedule,
    Patient,
    RetentionRule,
    ReturnConversion,
    Service,
)


class SubscriptionInactiveError(PermissionError):
    """Raised when a tenant's subscription is suspended or expired."""


class PrepaymentRequiredError(ValueError):
    """Raised when booking requires prepayment and prepayment_paid is False."""


class FollowUpNotFoundError(LookupError):
    """Raised when a follow-up token_code does not exist."""


class AlreadyConvertedError(ValueError):
    """Raised when a follow-up schedule has already been converted."""


def register_visit_schedules(
    *,
    tenant_id,
    patient: Patient,
    rule: RetentionRule | None = None,
    visit_date=None,
    correlation_id=None,
) -> list[FollowUpSchedule]:
    """Create FollowUpSchedule(s) with unique token_code for a patient visit."""
    operational, reason = is_subscription_operational(tenant_id)
    if not operational:
        raise SubscriptionInactiveError(reason)

    if str(patient.tenant_id) != str(tenant_id):
        raise PermissionError("بیمار انتخاب‌شده متعلق به این مستأجر نیست.")

    if patient.opted_out:
        raise ValueError("این بیمار دریافت پیام یادآور را لغو کرده است (opted_out).")

    if rule is not None:
        if str(rule.tenant_id) != str(tenant_id):
            raise PermissionError("قانون انتخاب‌شده متعلق به این مستأجر نیست.")
        if not rule.is_active:
            raise ValueError("قانون بازگشت انتخاب‌شده غیرفعال است.")
        rules = [rule]
    else:
        rules = list(
            RetentionRule.objects.for_tenant(tenant_id).filter(is_active=True)
        )
        if not rules:
            raise ValueError("هیچ قانون بازگشت فعالی برای این مستأجر تعریف نشده است.")

    visit_dt = visit_date or timezone.now()
    resolved_corr = correlation_id or get_current_correlation_id() or uuid.uuid4()
    created_schedules: list[FollowUpSchedule] = []

    with transaction.atomic():
        for r in rules:
            scheduled_for = visit_dt + timedelta(days=r.trigger_after_days)
            schedule = FollowUpSchedule.unscoped.create(
                tenant_id=tenant_id,
                patient=patient,
                rule=r,
                visit_date=visit_dt,
                scheduled_for=scheduled_for,
                status=FollowUpSchedule.Status.PENDING,
            )
            created_schedules.append(schedule)
            record_activity(
                tenant_id=tenant_id,
                actor_type=ActivityLog.ActorType.USER,
                actor_id=str(patient.id),
                action="schedule.created_from_visit",
                description=f"زمان‌بندی پیگیری برای «{patient.full_name}» با قانون «{r.title}» ثبت شد.",
                correlation_id=resolved_corr,
                metadata={
                    "schedule_id": str(schedule.id),
                    "rule_id": str(r.id),
                    "token_code": schedule.token_code,
                    "scheduled_for": scheduled_for.isoformat(),
                },
            )

    return created_schedules


def process_due_schedules(
    *,
    tenant_id=None,
    as_of=None,
    correlation_id=None,
    raise_on_suspended: bool = True,
) -> dict:
    """
    Transition due pending FollowUpSchedules to queued and publish retention.reminder_due.
    """
    if tenant_id is not None:
        operational, reason = is_subscription_operational(tenant_id)
        if not operational:
            if raise_on_suspended:
                raise SubscriptionInactiveError(reason)
            return {
                "queued_count": 0,
                "cancelled_opted_out_count": 0,
                "skipped_suspended_count": 1,
                "schedule_ids": [],
            }

    cutoff = as_of or timezone.now()
    resolved_corr = correlation_id or get_current_correlation_id() or uuid.uuid4()
    queued_ids: list[str] = []
    cancelled_count = 0
    skipped_suspended = 0
    events_to_publish: list[tuple[uuid.UUID, dict]] = []

    with transaction.atomic():
        qs = (
            FollowUpSchedule.unscoped.select_for_update()
            .select_related("patient", "rule")
            .filter(
                status=FollowUpSchedule.Status.PENDING,
                scheduled_for__lte=cutoff,
            )
            .order_by("scheduled_for")
        )
        if tenant_id is not None:
            qs = qs.filter(tenant_id=tenant_id)

        schedules = list(qs)
        tenant_ids = {s.tenant_id for s in schedules}
        snapshots = {
            snap.tenant_id: snap
            for snap in TenantSnapshot.objects.filter(tenant_id__in=tenant_ids)
        }

        for schedule in schedules:
            snap = snapshots.get(schedule.tenant_id)
            if snap is not None and not snap.can_run_retention:
                skipped_suspended += 1
                continue

            if schedule.patient.opted_out:
                schedule.status = FollowUpSchedule.Status.CANCELLED
                schedule.save(update_fields=["status", "updated_at"])
                cancelled_count += 1
                record_activity(
                    tenant_id=schedule.tenant_id,
                    actor_type=ActivityLog.ActorType.SYSTEM,
                    action="schedule.cancelled_opted_out",
                    description="زمان‌بندی پیگیری به دلیل لغو اشتراک بیمار لغو شد.",
                    correlation_id=resolved_corr,
                    metadata={"schedule_id": str(schedule.id)},
                )
                continue

            schedule.status = FollowUpSchedule.Status.QUEUED
            schedule.save(update_fields=["status", "updated_at"])
            queued_ids.append(str(schedule.id))

            clinic_name = snap.tenant_name if snap else ""
            payload = build_reminder_due_payload(schedule, clinic_name=clinic_name)
            events_to_publish.append((schedule.tenant_id, payload))

            record_activity(
                tenant_id=schedule.tenant_id,
                actor_type=ActivityLog.ActorType.SYSTEM,
                action="retention.reminder_due.queued",
                description=f"زمان‌بندی سررسیدشده برای «{schedule.patient.full_name}» در صف ارسال قرار گرفت.",
                correlation_id=resolved_corr,
                metadata={
                    "schedule_id": str(schedule.id),
                    "patient_id": str(schedule.patient_id),
                    "token_code": schedule.token_code,
                    "channel": schedule.rule.channel,
                },
            )

        if events_to_publish:
            def _publish_all():
                for t_id, payload in events_to_publish:
                    publish_event(
                        event_type=RETENTION_REMINDER_DUE,
                        tenant_id=t_id,
                        payload=payload,
                        correlation_id=resolved_corr,
                    )

            transaction.on_commit(_publish_all)

        # Auto-drop expired no_show recovery reminders so no further messages are sent
        expired_no_shows = list(
            FollowUpSchedule.unscoped.select_for_update()
            .filter(
                is_no_show_recovery=True,
                status__in=[
                    FollowUpSchedule.Status.QUEUED,
                    FollowUpSchedule.Status.SENT,
                ],
                expires_at__isnull=False,
                expires_at__lte=cutoff,
            )
            .filter(tenant_id=tenant_id)
            if tenant_id is not None
            else FollowUpSchedule.unscoped.select_for_update().filter(
                is_no_show_recovery=True,
                status__in=[
                    FollowUpSchedule.Status.QUEUED,
                    FollowUpSchedule.Status.SENT,
                ],
                expires_at__isnull=False,
                expires_at__lte=cutoff,
            )
        )
        dropped_count = 0
        for exp_sch in expired_no_shows:
            exp_sch.status = FollowUpSchedule.Status.DROPPED
            exp_sch.save(update_fields=["status", "updated_at"])
            dropped_count += 1
            record_activity(
                tenant_id=exp_sch.tenant_id,
                actor_type=ActivityLog.ActorType.SYSTEM,
                action="schedule.auto_dropped",
                description="پس از عدم مراجعه مجدد در مهلت یادآور عدم حضور، وضعیت به رهاشده (dropped) تغییر یافت.",
                correlation_id=resolved_corr,
                metadata={"schedule_id": str(exp_sch.id)},
            )

    return {
        "queued_count": len(queued_ids),
        "cancelled_opted_out_count": cancelled_count,
        "skipped_suspended_count": skipped_suspended,
        "dropped_count": dropped_count,
        "schedule_ids": queued_ids,
    }


def confirm_followup_by_token(
    *,
    token_code: str,
    revenue_amount: Decimal = Decimal("0"),
    cost_amount: Decimal | None = None,
    notes: str = "",
    correlation_id=None,
) -> ReturnConversion:
    """Confirm patient follow-up via public token_code and create ReturnConversion."""
    normalized_token = (token_code or "").strip().upper()
    resolved_corr = correlation_id or get_current_correlation_id() or uuid.uuid4()

    with transaction.atomic():
        schedule = (
            FollowUpSchedule.unscoped.select_for_update()
            .select_related(
                "patient",
                "rule",
                "source_appointment",
                "source_appointment__service",
            )
            .filter(token_code=normalized_token)
            .first()
        )
        if schedule is None:
            raise FollowUpNotFoundError("کد پیگیری معتبر نیست یا یافت نشد.")

        if schedule.status in {
            FollowUpSchedule.Status.CANCELLED,
            FollowUpSchedule.Status.DROPPED,
        }:
            raise ValueError("این یادآور لغو یا رهاشده است.")

        if (
            schedule.status == FollowUpSchedule.Status.CONVERTED
            or hasattr(schedule, "conversion")
        ):
            raise AlreadyConvertedError("بازگشت مربوط به این یادآور قبلاً ثبت شده است.")

        resolved_revenue = Decimal(str(revenue_amount or 0))
        if resolved_revenue <= 0:
            if (
                schedule.source_appointment is not None
                and schedule.source_appointment.service is not None
            ):
                resolved_revenue = schedule.source_appointment.service.price
            else:
                last_appt = (
                    Appointment.unscoped.filter(
                        tenant_id=schedule.tenant_id,
                        patient_phone=schedule.patient.phone,
                    )
                    .select_related("service")
                    .order_by("-scheduled_at")
                    .first()
                )
                if last_appt is not None and last_appt.service is not None:
                    resolved_revenue = last_appt.service.price

        resolved_cost = (
            cost_amount if cost_amount is not None else schedule.rule.estimated_cost
        )

        schedule.status = FollowUpSchedule.Status.CONVERTED
        schedule.save(update_fields=["status", "updated_at"])

        conversion = ReturnConversion.unscoped.create(
            tenant_id=schedule.tenant_id,
            schedule=schedule,
            patient=schedule.patient,
            revenue_amount=resolved_revenue,
            cost_amount=resolved_cost,
            notes=notes,
        )

        record_activity(
            tenant_id=schedule.tenant_id,
            actor_type=ActivityLog.ActorType.PATIENT,
            actor_id=str(schedule.patient_id),
            action="retention.conversion_recorded",
            description=f"بازگشت بیمار «{schedule.patient.full_name}» از طریق لینک پیگیری ثبت شد.",
            correlation_id=resolved_corr,
            metadata={
                "conversion_id": str(conversion.id),
                "schedule_id": str(schedule.id),
                "token_code": schedule.token_code,
                "revenue_amount": str(conversion.revenue_amount),
                "cost_amount": str(conversion.cost_amount),
            },
        )

        payload = build_conversion_recorded_payload(conversion)
        tenant_id = schedule.tenant_id
        transaction.on_commit(
            lambda: publish_event(
                event_type=RETENTION_CONVERSION_RECORDED,
                tenant_id=tenant_id,
                payload=payload,
                correlation_id=resolved_corr,
            )
        )

    return conversion


def compute_tenant_roi(tenant_id) -> dict:
    """Calculate return rate and financial ROI metrics strictly scoped to tenant_id."""
    schedules_qs = FollowUpSchedule.objects.for_tenant(tenant_id)
    total_schedules = schedules_qs.count()

    breakdown_raw = schedules_qs.values("status").annotate(total=Count("id"))
    status_breakdown = {choice: 0 for choice, _ in FollowUpSchedule.Status.choices}
    for row in breakdown_raw:
        status_breakdown[row["status"]] = row["total"]

    conversions_qs = ReturnConversion.objects.for_tenant(tenant_id)
    agg = conversions_qs.aggregate(
        converted_count=Count("id"),
        total_revenue=Sum("revenue_amount"),
        total_cost=Sum("cost_amount"),
    )

    converted_count = agg["converted_count"] or 0
    total_revenue = (agg["total_revenue"] or Decimal("0.00")).quantize(Decimal("0.01"))
    total_cost = (agg["total_cost"] or Decimal("0.00")).quantize(Decimal("0.01"))
    net_profit = (total_revenue - total_cost).quantize(Decimal("0.01"))

    conversion_rate = (
        round((converted_count / total_schedules) * 100, 2)
        if total_schedules > 0
        else 0.0
    )
    roi_percent = (
        round(float(net_profit / total_cost) * 100, 2)
        if total_cost > 0
        else 0.0
    )

    return {
        "tenant_id": str(tenant_id),
        "total_schedules": total_schedules,
        "status_breakdown": status_breakdown,
        "converted_count": converted_count,
        "conversion_rate_percent": conversion_rate,
        "total_revenue": str(total_revenue),
        "total_cost": str(total_cost),
        "net_profit": str(net_profit),
        "roi_percent": roi_percent,
    }


def book_appointment(
    *,
    tenant_id,
    service: Service,
    patient_phone: str,
    patient_name: str,
    scheduled_at,
    prepayment_paid: bool = False,
    payment_ref: str = "",
    discount_code: str = "",
    notes: str = "",
    skip_prepayment_check: bool = False,
    correlation_id=None,
) -> Appointment:
    """Book a customer or manual admin appointment while enforcing subscription and optional prepayment rules."""
    operational, reason = is_subscription_operational(tenant_id)
    if not operational:
        raise SubscriptionInactiveError(reason)

    if str(service.tenant_id) != str(tenant_id) or not service.is_active:
        raise ValueError("سرویس انتخاب‌شده معتبر یا فعال نیست.")

    snap = TenantSnapshot.objects.filter(tenant_id=tenant_id).first()
    prepay_amount = Decimal("0.00")
    if snap is not None and snap.requires_prepayment:
        if not prepayment_paid and not skip_prepayment_check:
            raise PrepaymentRequiredError(
                "این سازمان نیازمند پیش‌پرداخت است؛ لطفاً ابتدا پیش‌پرداخت را انجام دهید."
            )
        if prepayment_paid:
            prepay_amount = snap.prepayment_amount

    resolved_corr = correlation_id or get_current_correlation_id() or uuid.uuid4()
    normalized_discount = (discount_code or "").strip().upper()

    with transaction.atomic():
        Patient.unscoped.get_or_create(
            tenant_id=tenant_id,
            phone=patient_phone,
            defaults={"full_name": patient_name},
        )
        appointment = Appointment.unscoped.create(
            tenant_id=tenant_id,
            patient_phone=patient_phone,
            patient_name=patient_name,
            service=service,
            scheduled_at=scheduled_at,
            status=Appointment.Status.BOOKED,
            prepayment_paid=prepayment_paid,
            prepayment_amount=prepay_amount,
            payment_ref=payment_ref,
            discount_code=normalized_discount,
            notes=notes,
        )
        record_activity(
            tenant_id=tenant_id,
            actor_type=ActivityLog.ActorType.PATIENT,
            actor_id=patient_phone,
            action="appointment.booked",
            description=f"نوبت جدید برای «{service.title}» ثبت شد.",
            correlation_id=resolved_corr,
            metadata={
                "appointment_id": str(appointment.id),
                "service_id": str(service.id),
                "prepayment_paid": prepayment_paid,
            },
        )
    return appointment


def update_appointment_status(
    *,
    appointment: Appointment,
    new_status: str,
    no_show_expire_days: int = 7,
    correlation_id=None,
) -> tuple[Appointment, FollowUpSchedule | None]:
    """
    Transition appointment status and trigger automated retention workflows:
    - completed -> creates FollowUpSchedule based on service.default_followup_days
    - no_show -> creates immediate recovery FollowUpSchedule with discount_code & publishes retention.reminder_due
    """
    operational, reason = is_subscription_operational(appointment.tenant_id)
    if not operational and new_status in {
        Appointment.Status.COMPLETED,
        Appointment.Status.NO_SHOW,
    }:
        raise SubscriptionInactiveError(reason)

    resolved_corr = correlation_id or get_current_correlation_id() or uuid.uuid4()
    now = timezone.now()
    created_schedule: FollowUpSchedule | None = None

    with transaction.atomic():
        appointment.status = new_status
        appointment.save(update_fields=["status", "updated_at"])

        patient, _ = Patient.unscoped.get_or_create(
            tenant_id=appointment.tenant_id,
            phone=appointment.patient_phone,
            defaults={"full_name": appointment.patient_name},
        )

        if new_status == Appointment.Status.COMPLETED and not patient.opted_out:
            rule, _ = RetentionRule.unscoped.get_or_create(
                tenant_id=appointment.tenant_id,
                title=f"پیگیری {appointment.service.title}",
                defaults={
                    "category": RetentionRule.Category.POST_VISIT,
                    "trigger_after_days": appointment.service.default_followup_days,
                    "discount_code_prefix": "DRF",
                    "is_active": True,
                },
            )
            created_schedule = FollowUpSchedule.unscoped.create(
                tenant_id=appointment.tenant_id,
                patient=patient,
                rule=rule,
                source_appointment=appointment,
                visit_date=now,
                scheduled_for=now
                + timedelta(days=appointment.service.default_followup_days),
                status=FollowUpSchedule.Status.PENDING,
            )
            record_activity(
                tenant_id=appointment.tenant_id,
                actor_type=ActivityLog.ActorType.USER,
                action="appointment.completed.followup_created",
                description=f"نوبت انجام شد و یادآور +{appointment.service.default_followup_days} روز ساخته شد.",
                correlation_id=resolved_corr,
                metadata={
                    "appointment_id": str(appointment.id),
                    "schedule_id": str(created_schedule.id),
                    "token_code": created_schedule.token_code,
                },
            )

        elif new_status == Appointment.Status.NO_SHOW and not patient.opted_out:
            rule, _ = RetentionRule.unscoped.get_or_create(
                tenant_id=appointment.tenant_id,
                title="یادآور جبرانی عدم حضور",
                defaults={
                    "category": RetentionRule.Category.OTHER,
                    "trigger_after_days": 0,
                    "discount_code_prefix": "COMEBACK",
                    "template_code": "no_show_recovery",
                    "is_active": True,
                },
            )
            created_schedule = FollowUpSchedule.unscoped.create(
                tenant_id=appointment.tenant_id,
                patient=patient,
                rule=rule,
                source_appointment=appointment,
                visit_date=appointment.scheduled_at,
                scheduled_for=now,
                status=FollowUpSchedule.Status.QUEUED,
                is_no_show_recovery=True,
                expires_at=now + timedelta(days=no_show_expire_days),
            )
            snap = TenantSnapshot.objects.filter(
                tenant_id=appointment.tenant_id
            ).first()
            clinic_name = snap.tenant_name if snap else ""
            payload = build_reminder_due_payload(
                created_schedule, clinic_name=clinic_name
            )
            t_id = appointment.tenant_id
            transaction.on_commit(
                lambda: publish_event(
                    event_type=RETENTION_REMINDER_DUE,
                    tenant_id=t_id,
                    payload=payload,
                    correlation_id=resolved_corr,
                )
            )
            record_activity(
                tenant_id=appointment.tenant_id,
                actor_type=ActivityLog.ActorType.SYSTEM,
                action="appointment.no_show.recovery_queued",
                description="عدم حضور ثبت شد و یادآور فوری با کد تخفیف ارسال گردید.",
                correlation_id=resolved_corr,
                metadata={
                    "appointment_id": str(appointment.id),
                    "schedule_id": str(created_schedule.id),
                    "discount_code": created_schedule.discount_code,
                    "token_code": created_schedule.token_code,
                },
            )
        else:
            record_activity(
                tenant_id=appointment.tenant_id,
                actor_type=ActivityLog.ActorType.USER,
                action=f"appointment.{new_status}",
                description=f"وضعیت نوبت به {new_status} تغییر یافت.",
                correlation_id=resolved_corr,
                metadata={"appointment_id": str(appointment.id)},
            )

    return appointment, created_schedule


def mark_schedule_dropped(
    schedule: FollowUpSchedule, *, correlation_id=None
) -> FollowUpSchedule:
    """Explicitly mark a follow-up schedule as dropped so no further messages are sent."""
    resolved_corr = correlation_id or get_current_correlation_id() or uuid.uuid4()
    with transaction.atomic():
        schedule.status = FollowUpSchedule.Status.DROPPED
        schedule.save(update_fields=["status", "updated_at"])
        record_activity(
            tenant_id=schedule.tenant_id,
            actor_type=ActivityLog.ActorType.USER,
            action="schedule.dropped",
            description="مراجع پس از یادآور مراجعه نکرد و وضعیت به رهاشده (dropped) تغییر یافت.",
            correlation_id=resolved_corr,
            metadata={"schedule_id": str(schedule.id), "token_code": schedule.token_code},
        )
    return schedule


def get_campaign_audience_preview(tenant_id) -> dict:
    """Return audience counts and 7-day recent campaign warning for a tenant."""
    now = timezone.now()
    patients_qs = Patient.objects.for_tenant(tenant_id)
    total_customers = patients_qs.count()
    active_customers = patients_qs.filter(opted_out=False).count()
    opted_out_customers = total_customers - active_customers

    recent_campaign = (
        BroadcastCampaign.objects.for_tenant(tenant_id)
        .filter(sent_at__gte=now - timedelta(days=7))
        .order_by("-sent_at")
        .first()
    )
    return {
        "total_customers": total_customers,
        "active_customers": active_customers,
        "opted_out_customers": opted_out_customers,
        "recent_campaign_warning": recent_campaign is not None,
        "last_campaign_sent_at": (
            recent_campaign.sent_at.isoformat() if recent_campaign and recent_campaign.sent_at else None
        ),
    }


def _render_campaign_message(
    *, template: str, patient: Patient, campaign: BroadcastCampaign, clinic_name: str
) -> str:
    body = (template or "").strip()
    replacements = {
        "{patient_name}": patient.full_name,
        "{clinic_name}": clinic_name or "کلینیک",
        "{discount_percent}": str(campaign.discount_percent),
        "{discount_code}": campaign.discount_code,
    }
    for key, val in replacements.items():
        body = body.replace(key, val)
    if campaign.discount_code not in body:
        body = f"{body}\nکد تخفیف: {campaign.discount_code}"
    return body


def create_and_send_broadcast_campaign(
    *,
    tenant_id,
    title: str,
    discount_percent: int,
    message_template: str,
    discount_code: str = "",
    expires_at=None,
    duration_days: int = 7,
    correlation_id=None,
) -> BroadcastCampaign:
    """Create a BroadcastCampaign and publish campaign.broadcast_due for all active (non-opted-out) patients."""
    operational, reason = is_subscription_operational(tenant_id)
    if not operational:
        raise SubscriptionInactiveError(reason)

    resolved_corr = correlation_id or get_current_correlation_id() or uuid.uuid4()
    now = timezone.now()
    resolved_expires = expires_at or (now + timedelta(days=duration_days))

    snap = TenantSnapshot.objects.filter(tenant_id=tenant_id).first()
    clinic_name = snap.tenant_name if snap else "کلینیک"

    with transaction.atomic():
        all_patients = list(Patient.objects.for_tenant(tenant_id).order_by("created_at"))
        active_patients = [p for p in all_patients if not p.opted_out]
        excluded_count = len(all_patients) - len(active_patients)

        campaign = BroadcastCampaign(
            tenant_id=tenant_id,
            title=title.strip(),
            discount_percent=discount_percent,
            discount_code=(discount_code or "").strip().upper(),
            message_template=message_template.strip(),
            expires_at=resolved_expires,
            status=BroadcastCampaign.Status.SENT,
            target_count=len(active_patients),
            excluded_opted_out_count=excluded_count,
            sent_at=now,
        )
        campaign.save()

        events_to_publish: list[tuple[uuid.UUID, dict]] = []
        for patient in active_patients:
            idem_key = f"campaign:{campaign.id}:patient:{patient.id}"
            deterministic_event_id = uuid.uuid5(uuid.NAMESPACE_URL, idem_key)
            body = _render_campaign_message(
                template=campaign.message_template,
                patient=patient,
                campaign=campaign,
                clinic_name=clinic_name,
            )
            payload = build_campaign_broadcast_due_payload(
                campaign=campaign,
                patient=patient,
                message_body=body,
                idempotency_key=idem_key,
            )
            events_to_publish.append((deterministic_event_id, payload))

        if events_to_publish:
            t_id = campaign.tenant_id

            def _publish_campaign_events():
                for evt_id, payload in events_to_publish:
                    publish_event(
                        event_type=CAMPAIGN_BROADCAST_DUE,
                        tenant_id=t_id,
                        payload=payload,
                        correlation_id=resolved_corr,
                        event_id=evt_id,
                    )

            transaction.on_commit(_publish_campaign_events)

        record_activity(
            tenant_id=campaign.tenant_id,
            actor_type=ActivityLog.ActorType.USER,
            action="campaign.broadcast_sent",
            description=(
                f"کمپین تخفیف «{campaign.title}» ({campaign.discount_percent}٪، کد {campaign.discount_code}) "
                f"برای {campaign.target_count} مشتری فعال ارسال شد."
            ),
            correlation_id=resolved_corr,
            metadata={
                "campaign_id": str(campaign.id),
                "discount_code": campaign.discount_code,
                "discount_percent": campaign.discount_percent,
                "target_count": campaign.target_count,
                "excluded_opted_out_count": campaign.excluded_opted_out_count,
            },
        )
    return campaign
