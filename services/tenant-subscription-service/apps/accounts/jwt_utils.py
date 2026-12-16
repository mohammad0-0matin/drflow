"""JWT signing and verification helpers for tenant-subscription-service."""

from datetime import datetime, timedelta, timezone
import jwt
from django.conf import settings
from rest_framework.exceptions import AuthenticationFailed

from apps.accounts.models import User


def issue_access_token(user: User) -> str:
    now = datetime.now(timezone.utc)
    exp = now + timedelta(seconds=settings.JWT_ACCESS_TTL_SECONDS)
    owned_ids = [str(tid) for tid in user.owned_tenants.values_list("id", flat=True)]
    if user.tenant_id and str(user.tenant_id) not in owned_ids:
        owned_ids.append(str(user.tenant_id))
    payload = {
        "sub": str(user.id),
        "user_id": str(user.id),
        "phone": user.phone,
        "is_platform_admin": bool(user.is_platform_admin),
        "tenant_id": str(user.tenant_id) if user.tenant_id else None,
        "tenant_ids": owned_ids,
        "iat": int(now.timestamp()),
        "exp": int(exp.timestamp()),
    }
    return jwt.encode(
        payload, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM
    )


def decode_access_token(token: str) -> dict:
    try:
        return jwt.decode(
            token,
            settings.JWT_SECRET_KEY,
            algorithms=[settings.JWT_ALGORITHM],
        )
    except jwt.ExpiredSignatureError as exc:
        raise AuthenticationFailed("توکن احراز هویت منقضی شده است.") from exc
    except jwt.InvalidTokenError as exc:
        raise AuthenticationFailed("توکن احراز هویت نامعتبر است.") from exc


def get_authenticated_user(request) -> User:
    auth_header = request.headers.get("Authorization", "").strip()
    if not auth_header.lower().startswith("bearer "):
        raise AuthenticationFailed("ارسال توکن Bearer در هدر Authorization الزامی است.")
    token = auth_header.split(" ", 1)[1].strip()
    claims = decode_access_token(token)
    user_id = claims.get("user_id") or claims.get("sub")
    if not user_id:
        raise AuthenticationFailed("شناسه کاربر در توکن یافت نشد.")

    user = User.objects.select_related("tenant").filter(id=user_id, is_active=True).first()
    if user is None:
        raise AuthenticationFailed("حساب کاربری یافت نشد یا غیرفعال است.")
    return user


def get_optional_authenticated_user(request) -> User | None:
    auth_header = request.headers.get("Authorization", "").strip()
    if not auth_header:
        return None
    return get_authenticated_user(request)
