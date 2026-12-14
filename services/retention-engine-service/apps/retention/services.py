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
    RETENTION_CONVERSION_RECORDED,
    RETENTION_REMINDER_DUE,
    build_conversion_recorded_payload,
    build_reminder_due_payload,
)
from apps.events.publisher import publish_event
from apps.retention.models import (
    FollowUpSchedule,
    Patient,
    RetentionRule,
    ReturnConversion,
)


class SubscriptionInactiveError(PermissionError):
    """Raised when a tenant's subscription is suspended or expired."""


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

    return {
        "queued_count": len(queued_ids),
        "cancelled_opted_out_count": cancelled_count,
        "skipped_suspended_count": skipped_suspended,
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
            .select_related("patient", "rule")
            .filter(token_code=normalized_token)
            .first()
        )
        if schedule is None:
            raise FollowUpNotFoundError("کد پیگیری معتبر نیست یا یافت نشد.")

        if schedule.status == FollowUpSchedule.Status.CANCELLED:
            raise ValueError("این یادآور لغو شده است.")

        if (
            schedule.status == FollowUpSchedule.Status.CONVERTED
            or hasattr(schedule, "conversion")
        ):
            raise AlreadyConvertedError("بازگشت مربوط به این یادآور قبلاً ثبت شده است.")

        resolved_cost = (
            cost_amount if cost_amount is not None else schedule.rule.estimated_cost
        )

        schedule.status = FollowUpSchedule.Status.CONVERTED
        schedule.save(update_fields=["status", "updated_at"])

        conversion = ReturnConversion.unscoped.create(
            tenant_id=schedule.tenant_id,
            schedule=schedule,
            patient=schedule.patient,
            revenue_amount=revenue_amount,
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
