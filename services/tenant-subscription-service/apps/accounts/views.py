"""DRF views for dual authentication (OTP + Password) and user profile."""

from django.db import transaction
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.jwt_utils import get_authenticated_user, issue_access_token
from apps.accounts.models import OTPCode, User
from apps.accounts.serializers import (
    OTPRequestSerializer,
    OTPVerifySerializer,
    PasswordLoginSerializer,
    SetPasswordSerializer,
    UserProfileSerializer,
)
from apps.core.models import ActivityLog, record_activity
from apps.subscriptions.models import Subscription
from apps.subscriptions.serializers import SubscriptionSerializer
from apps.tenants.models import Tenant


class OTPRequestView(APIView):
    """Issue a 6-digit simulated OTP expiring in 5 minutes."""

    authentication_classes = []
    permission_classes = []

    def post(self, request):
        serializer = OTPRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        phone = serializer.validated_data["phone"].strip()

        otp = OTPCode.issue_for_phone(phone=phone, ttl_minutes=5)
        return Response(
            {
                "detail": "کد تایید ۶ رقمی ارسال شد (اعتبار ۵ دقیقه).",
                "phone": phone,
                "expires_in_seconds": 300,
                "debug_otp": otp.code,
            },
            status=status.HTTP_200_OK,
        )


class OTPVerifyView(APIView):
    """Verify OTP code, auto-register new users if needed, and issue JWT."""

    authentication_classes = []
    permission_classes = []

    def post(self, request):
        serializer = OTPVerifySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        phone = data["phone"].strip()
        code = data["code"].strip()

        otp = (
            OTPCode.objects.filter(phone=phone, code=code, is_used=False)
            .order_by("-created_at")
            .first()
        )
        if otp is None or not otp.is_valid:
            return Response(
                {"detail": "کد تایید نامعتبر یا منقضی شده است."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        tenant = None
        if data.get("tenant_id"):
            tenant = Tenant.objects.filter(
                id=data["tenant_id"], is_active=True
            ).first()
            if tenant is None:
                return Response(
                    {"detail": "سازمان انتخاب‌شده یافت نشد یا غیرفعال است."},
                    status=status.HTTP_404_NOT_FOUND,
                )

        with transaction.atomic():
            otp.is_used = True
            otp.save(update_fields=["is_used"])

            user = User.objects.select_related("tenant").filter(phone=phone).first()
            created = False
            if user is None:
                user = User.objects.create(
                    phone=phone,
                    full_name=(data.get("full_name") or "").strip(),
                    role=data.get("role", User.Role.CUSTOMER),
                    tenant=tenant,
                )
                created = True
            else:
                if not user.is_active:
                    return Response(
                        {"detail": "حساب کاربری غیرفعال است."},
                        status=status.HTTP_403_FORBIDDEN,
                    )
                if data.get("full_name") and not user.full_name:
                    user.full_name = data["full_name"].strip()
                    user.save(update_fields=["full_name", "updated_at"])

            if user.tenant_id:
                record_activity(
                    tenant_id=user.tenant_id,
                    actor_type=ActivityLog.ActorType.USER,
                    actor_id=str(user.id),
                    action="auth.otp_verified",
                    description=f"کاربر {user.phone} از طریق OTP وارد سامانه شد.",
                    correlation_id=getattr(request, "correlation_id", None),
                    metadata={"created": created, "role": user.role},
                )

        token = issue_access_token(user)
        return Response(
            {
                "access_token": token,
                "token_type": "bearer",
                "created": created,
                "user": UserProfileSerializer(user).data,
            },
            status=status.HTTP_200_OK,
        )


class PasswordLoginView(APIView):
    """Authenticate using phone + password and issue JWT."""

    authentication_classes = []
    permission_classes = []

    def post(self, request):
        serializer = PasswordLoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        phone = serializer.validated_data["phone"].strip()
        raw_password = serializer.validated_data["password"]

        user = User.objects.select_related("tenant").filter(phone=phone).first()
        if user is None or not user.check_password(raw_password):
            return Response(
                {"detail": "شماره تماس یا رمز عبور نادرست است."},
                status=status.HTTP_401_UNAUTHORIZED,
            )
        if not user.is_active:
            return Response(
                {"detail": "حساب کاربری غیرفعال است."},
                status=status.HTTP_403_FORBIDDEN,
            )

        if user.tenant_id:
            record_activity(
                tenant_id=user.tenant_id,
                actor_type=ActivityLog.ActorType.USER,
                actor_id=str(user.id),
                action="auth.password_login",
                description=f"کاربر {user.phone} با رمز عبور وارد سامانه شد.",
                correlation_id=getattr(request, "correlation_id", None),
                metadata={"role": user.role},
            )

        token = issue_access_token(user)
        return Response(
            {
                "access_token": token,
                "token_type": "bearer",
                "user": UserProfileSerializer(user).data,
            },
            status=status.HTTP_200_OK,
        )


class SetPasswordView(APIView):
    """Set or update password for the currently authenticated user."""

    authentication_classes = []
    permission_classes = []

    def post(self, request):
        user = get_authenticated_user(request)
        serializer = SetPasswordSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        user.set_password(serializer.validated_data["password"])
        user.save(update_fields=["password", "updated_at"])

        if user.tenant_id:
            record_activity(
                tenant_id=user.tenant_id,
                actor_type=ActivityLog.ActorType.USER,
                actor_id=str(user.id),
                action="auth.password_set",
                description="رمز عبور حساب کاربری تنظیم/تغییر یافت.",
                correlation_id=getattr(request, "correlation_id", None),
            )

        return Response(
            {
                "detail": "رمز عبور با موفقیت ثبت شد.",
                "user": UserProfileSerializer(user).data,
            },
            status=status.HTTP_200_OK,
        )


class AuthMeView(APIView):
    """Return current authenticated user's profile, role, and tenant subscription status."""

    authentication_classes = []
    permission_classes = []

    def get(self, request):
        user = get_authenticated_user(request)
        subscription_data = None
        if user.tenant_id:
            sub = (
                Subscription.unscoped.filter(tenant_id=user.tenant_id)
                .select_related("plan")
                .order_by("-starts_at")
                .first()
            )
            if sub is not None:
                subscription_data = SubscriptionSerializer(sub).data

        return Response(
            {
                "user": UserProfileSerializer(user).data,
                "subscription": subscription_data,
            },
            status=status.HTTP_200_OK,
        )
