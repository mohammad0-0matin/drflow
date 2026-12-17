"""Notification rendering, preference/subscription gating, dispatch simulation, and opt-out services."""

import os
import uuid
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from apps.core.context import get_current_correlation_id
from apps.core.models import ActivityLog, TenantSnapshot, record_activity
from apps.events.contracts import (
    NOTIFICATION_DISPATCHED,
    NOTIFICATION_FAILED,
    NOTIFICATION_UNSUBSCRIBED,
    build_notification_dispatched_payload,
    build_notification_failed_payload,
    build_unsubscribed_payload,
)
from apps.events.publisher import publish_event
from apps.notifications.models import (
    DeliveryLog,
    MessageDispatch,
    NotificationPreference,
)


class PreferenceNotFoundError(LookupError):
    """Raised when an unsubscribe token or preference record is not found."""


def render_notification_body(template_code: str, payload: dict) -> str:
    """Render a clean Persian notification body from template_code and payload vars."""
    vars_dict = payload.get("template_vars") if isinstance(payload.get("template_vars"), dict) else {}
    customer_name = (
        vars_dict.get("customer_name")
        or payload.get("customer_name")
        or "مراجع گرامی"
    )
    clinic_name = vars_dict.get("clinic_name") or "کلینیک"
    days = vars_dict.get("days_since_last_visit")
    token_code = vars_dict.get("token_code")
    discount_code = vars_dict.get("discount_code")

    parts = [f"{customer_name} عزیز، سلام از {clinic_name}."]
    if template_code == "visit_followup_30d" or days:
        parts.append(
            f"از آخرین مراجعه شما {days or 30} روز گذشته است؛ زمان چکاپ و پیگیری شما فرا رسیده است."
        )
    else:
        parts.append("یادآوری وقت پیگیری شما ثبت شده است.")

    if discount_code:
        parts.append(f"کد تخفیف اختصاصی: {discount_code}")
    if token_code:
        parts.append(f"کد پیگیری رزرو: {token_code}")

    return " ".join(parts)


def find_recipient_preference(
    tenant_id, phone: str = "", email: str = ""
) -> NotificationPreference | None:
    """Find matching NotificationPreference scoped strictly to tenant_id."""
    qs = NotificationPreference.unscoped.filter(tenant_id=tenant_id)
    query = Q()
    if phone:
        query |= Q(recipient_phone=phone)
    if email:
        query |= Q(recipient_email=email)
    if not query:
        return None
    return qs.filter(query).first()


def _simulate_provider_send(dispatch: MessageDispatch) -> tuple[bool, str, str, str]:
    """
    Simulate channel provider dispatch.
    Returns (success, provider_name, provider_message_id_or_error_code, error_message).
    """
    provider = f"mock_{dispatch.channel}_gateway"
    payload = dispatch.payload_json or {}

    if payload.get("simulate_failure"):
        error_code = str(payload.get("simulate_error_code") or "PROVIDER_TIMEOUT")
        error_msg = str(
            payload.get("simulate_error_message")
            or "Upstream notification provider timed out."
        )
        return False, provider, error_code, error_msg

    if dispatch.channel == MessageDispatch.Channel.SMS and not dispatch.recipient_phone:
        return False, provider, "MISSING_PHONE", "شماره تماس مخاطب برای ارسال پیامک موجود نیست."

    if dispatch.channel == MessageDispatch.Channel.EMAIL and not dispatch.recipient_email:
        return False, provider, "MISSING_EMAIL", "ایمیل مخاطب برای ارسال ایمیل موجود نیست."

    msg_id = f"msg_{uuid.uuid4().hex[:12]}"
    return True, provider, msg_id, ""


def _record_blocked(
    *,
    dispatch: MessageDispatch,
    response_code: str,
    reason: str,
    correlation_id,
) -> MessageDispatch:
    dispatch.status = MessageDispatch.Status.BLOCKED
    dispatch.error_message = reason
    dispatch.save(update_fields=["status", "error_message", "updated_at"])

    DeliveryLog.unscoped.create(
        tenant_id=dispatch.tenant_id,
        dispatch=dispatch,
        attempt_number=dispatch.retry_count + 1,
        provider=f"mock_{dispatch.channel}_gateway",
        status=MessageDispatch.Status.BLOCKED,
        response_code=response_code,
        detail=reason,
    )
    record_activity(
        tenant_id=dispatch.tenant_id,
        actor_type=ActivityLog.ActorType.SYSTEM,
        action="notification.blocked",
        description=f"ارسال پیام مسدود شد: {reason}",
        correlation_id=correlation_id,
        metadata={
            "dispatch_id": str(dispatch.id),
            "recall_task_id": str(dispatch.recall_task_id) if dispatch.recall_task_id else None,
            "response_code": response_code,
        },
    )
    return dispatch


def execute_dispatch(
    dispatch: MessageDispatch, *, correlation_id=None
) -> MessageDispatch:
    """Evaluate subscription/preference gates and execute simulated delivery."""
    resolved_corr = correlation_id or get_current_correlation_id() or uuid.uuid4()

    with transaction.atomic():
        snap = (
            TenantSnapshot.objects.select_for_update()
            .filter(tenant_id=dispatch.tenant_id)
            .first()
        )
        if snap is not None:
            if not snap.can_dispatch:
                return _record_blocked(
                    dispatch=dispatch,
                    response_code="SUBSCRIPTION_BLOCKED",
                    reason="اشتراک سازمان تعلیق یا غیرفعال است.",
                    correlation_id=resolved_corr,
                )
            if not snap.has_quota_remaining:
                return _record_blocked(
                    dispatch=dispatch,
                    response_code="QUOTA_EXCEEDED",
                    reason="سهمیه ماهانه ارسال اعلان سازمان به اتمام رسیده است.",
                    correlation_id=resolved_corr,
                )

        pref = find_recipient_preference(
            dispatch.tenant_id,
            phone=dispatch.recipient_phone,
            email=dispatch.recipient_email,
        )
        if pref is None and (dispatch.recipient_phone or dispatch.recipient_email):
            pref = NotificationPreference.unscoped.create(
                tenant_id=dispatch.tenant_id,
                recipient_phone=dispatch.recipient_phone,
                recipient_email=dispatch.recipient_email,
            )

        if pref is not None:
            if not pref.allows_channel(dispatch.channel):
                return _record_blocked(
                    dispatch=dispatch,
                    response_code="RECIPIENT_OPTED_OUT",
                    reason="مخاطب دریافت اعلان در این کانال را لغو کرده است.",
                    correlation_id=resolved_corr,
                )
            month_start = timezone.now().replace(
                day=1, hour=0, minute=0, second=0, microsecond=0
            )
            contact_q = Q()
            if dispatch.recipient_phone:
                contact_q |= Q(recipient_phone=dispatch.recipient_phone)
            if dispatch.recipient_email:
                contact_q |= Q(recipient_email=dispatch.recipient_email)
            sent_this_month = (
                MessageDispatch.unscoped.filter(
                    tenant_id=dispatch.tenant_id,
                    status__in=[
                        MessageDispatch.Status.SENT,
                        MessageDispatch.Status.DELIVERED,
                    ],
                    created_at__gte=month_start,
                )
                .filter(contact_q)
                .count()
            )
            if pref.monthly_limit > 0 and sent_this_month >= pref.monthly_limit:
                return _record_blocked(
                    dispatch=dispatch,
                    response_code="RECIPIENT_MONTHLY_LIMIT",
                    reason="سقف مجاز دریافت پیام ماهانه برای این مخاطب تکمیل شده است.",
                    correlation_id=resolved_corr,
                )

            if pref.unsubscribe_token and "لغو پیامک" not in (dispatch.rendered_body or ""):
                frontend_base = os.getenv("FRONTEND_BASE_URL", "").strip().rstrip("/")
                if frontend_base:
                    optout_footer = f"\nلغو پیامک: {frontend_base}/unsubscribe?token={pref.unsubscribe_token}"
                else:
                    optout_footer = f"\nکد لغو پیامک: {pref.unsubscribe_token}"
                dispatch.rendered_body = f"{dispatch.rendered_body}{optout_footer}".strip()

        success, provider, code_or_msg_id, error_msg = _simulate_provider_send(dispatch)
        attempt = dispatch.retry_count + 1

        if success:
            now = timezone.now()
            dispatch.status = MessageDispatch.Status.SENT
            dispatch.provider = provider
            dispatch.provider_message_id = code_or_msg_id
            dispatch.error_message = ""
            dispatch.sent_at = now
            dispatch.save(
                update_fields=[
                    "status",
                    "provider",
                    "provider_message_id",
                    "error_message",
                    "sent_at",
                    "rendered_body",
                    "updated_at",
                ]
            )
            if snap is not None:
                snap.used_monthly_quota += 1
                snap.save(update_fields=["used_monthly_quota", "synced_at"])

            DeliveryLog.unscoped.create(
                tenant_id=dispatch.tenant_id,
                dispatch=dispatch,
                attempt_number=attempt,
                provider=provider,
                status=MessageDispatch.Status.SENT,
                provider_message_id=code_or_msg_id,
                response_code="200_OK",
                detail="پیام با موفقیت به ارائه‌دهنده تحویل داده شد.",
            )
            record_activity(
                tenant_id=dispatch.tenant_id,
                actor_type=ActivityLog.ActorType.SYSTEM,
                action="notification.dispatched",
                description=f"اعلان از طریق {dispatch.channel} ارسال شد.",
                correlation_id=resolved_corr,
                metadata={
                    "dispatch_id": str(dispatch.id),
                    "recall_task_id": str(dispatch.recall_task_id) if dispatch.recall_task_id else None,
                    "provider_message_id": code_or_msg_id,
                },
            )
            payload = build_notification_dispatched_payload(dispatch)
            t_id = dispatch.tenant_id
            transaction.on_commit(
                lambda: publish_event(
                    event_type=NOTIFICATION_DISPATCHED,
                    tenant_id=t_id,
                    payload=payload,
                    correlation_id=resolved_corr,
                )
            )
        else:
            dispatch.status = MessageDispatch.Status.FAILED
            dispatch.provider = provider
            dispatch.error_message = error_msg
            dispatch.save(
                update_fields=["status", "provider", "error_message", "rendered_body", "updated_at"]
            )
            DeliveryLog.unscoped.create(
                tenant_id=dispatch.tenant_id,
                dispatch=dispatch,
                attempt_number=attempt,
                provider=provider,
                status=MessageDispatch.Status.FAILED,
                response_code=code_or_msg_id,
                detail=error_msg,
            )
            record_activity(
                tenant_id=dispatch.tenant_id,
                actor_type=ActivityLog.ActorType.SYSTEM,
                action="notification.failed",
                description=f"ارسال اعلان با خطا مواجه شد: {error_msg}",
                correlation_id=resolved_corr,
                metadata={
                    "dispatch_id": str(dispatch.id),
                    "recall_task_id": str(dispatch.recall_task_id) if dispatch.recall_task_id else None,
                    "error_code": code_or_msg_id,
                },
            )
            payload = build_notification_failed_payload(
                dispatch, error_code=code_or_msg_id
            )
            t_id = dispatch.tenant_id
            transaction.on_commit(
                lambda: publish_event(
                    event_type=NOTIFICATION_FAILED,
                    tenant_id=t_id,
                    payload=payload,
                    correlation_id=resolved_corr,
                )
            )

    return dispatch


def mark_dispatch_delivered(
    dispatch: MessageDispatch, *, correlation_id=None
) -> MessageDispatch:
    """Mark a sent dispatch as delivered and append a DeliveryLog."""
    resolved_corr = correlation_id or get_current_correlation_id() or uuid.uuid4()
    with transaction.atomic():
        dispatch.status = MessageDispatch.Status.DELIVERED
        dispatch.save(update_fields=["status", "updated_at"])
        DeliveryLog.unscoped.create(
            tenant_id=dispatch.tenant_id,
            dispatch=dispatch,
            attempt_number=dispatch.retry_count + 1,
            provider=dispatch.provider or f"mock_{dispatch.channel}_gateway",
            status=MessageDispatch.Status.DELIVERED,
            provider_message_id=dispatch.provider_message_id,
            response_code="DELIVERED_ACK",
            detail="تایید تحویل نهایی پیام ثبت شد.",
        )
        record_activity(
            tenant_id=dispatch.tenant_id,
            actor_type=ActivityLog.ActorType.ADMIN,
            action="notification.marked_delivered",
            description="وضعیت اعلان به تحویل‌شده (delivered) تغییر یافت.",
            correlation_id=resolved_corr,
            metadata={"dispatch_id": str(dispatch.id)},
        )
    return dispatch


def unsubscribe_recipient(
    *,
    token: str | None = None,
    tenant_id=None,
    recipient_phone: str = "",
    recipient_email: str = "",
    customer_id=None,
    correlation_id=None,
) -> NotificationPreference:
    """Opt out a recipient publicly by token or tenant_id + contact and publish event."""
    resolved_corr = correlation_id or get_current_correlation_id() or uuid.uuid4()

    with transaction.atomic():
        if token:
            pref = NotificationPreference.unscoped.select_for_update().filter(
                unsubscribe_token=token.strip().upper()
            ).first()
            if pref is None:
                raise PreferenceNotFoundError("توکن لغو اشتراک معتبر نیست یا یافت نشد.")
        else:
            if not tenant_id or (not recipient_phone and not recipient_email):
                raise ValueError(
                    "برای لغو اشتراک بدون توکن، ارسال tenant_id و شماره تماس یا ایمیل الزامی است."
                )
            pref = find_recipient_preference(
                tenant_id, phone=recipient_phone, email=recipient_email
            )
            if pref is None:
                pref = NotificationPreference.unscoped.create(
                    tenant_id=tenant_id,
                    recipient_phone=recipient_phone,
                    recipient_email=recipient_email,
                    opted_out=True,
                )

        if not pref.opted_out:
            pref.opted_out = True
            pref.save(update_fields=["opted_out", "updated_at"])

        # Block any still-queued dispatches for this recipient
        contact_q = Q()
        if pref.recipient_phone:
            contact_q |= Q(recipient_phone=pref.recipient_phone)
        if pref.recipient_email:
            contact_q |= Q(recipient_email=pref.recipient_email)
        if contact_q:
            MessageDispatch.unscoped.filter(
                tenant_id=pref.tenant_id, status=MessageDispatch.Status.QUEUED
            ).filter(contact_q).update(
                status=MessageDispatch.Status.BLOCKED,
                error_message="مخاطب لغو اشتراک کرد.",
            )

        record_activity(
            tenant_id=pref.tenant_id,
            actor_type=ActivityLog.ActorType.RECIPIENT,
            actor_id=str(pref.id),
            action="notification.unsubscribed",
            description="لغو اشتراک دریافت پیام‌های یادآور برای مخاطب ثبت شد.",
            correlation_id=resolved_corr,
            metadata={
                "preference_id": str(pref.id),
                "recipient_phone": pref.recipient_phone,
                "recipient_email": pref.recipient_email,
            },
        )

        payload = build_unsubscribed_payload(pref, customer_id=customer_id)
        t_id = pref.tenant_id
        transaction.on_commit(
            lambda: publish_event(
                event_type=NOTIFICATION_UNSUBSCRIBED,
                tenant_id=t_id,
                payload=payload,
                correlation_id=resolved_corr,
            )
        )

    return pref
