"""JWT verification, unified access control, and X-Tenant-ID validation for DrFlow API Gateway."""

from dataclasses import dataclass
import uuid
import jwt
from fastapi import Request

from app.config import settings


class GatewayAuthError(Exception):
    """Raised when JWT or X-Tenant-ID validation fails."""

    def __init__(self, detail: str, status_code: int) -> None:
        super().__init__(detail)
        self.detail = detail
        self.status_code = status_code


@dataclass(frozen=True)
class TenantIdentity:
    tenant_id: str | None
    user_id: str | None = None
    is_platform_admin: bool = False
    phone: str | None = None
    auth_source: str = "none"


def _validate_uuid(raw_value: str, label: str) -> str:
    try:
        return str(uuid.UUID(str(raw_value).strip()))
    except (ValueError, TypeError) as exc:
        raise GatewayAuthError(
            f"{label} باید یک UUID معتبر باشد.", status_code=400
        ) from exc


def resolve_identity(
    request: Request,
    *,
    require_tenant: bool,
    require_auth: bool = False,
) -> TenantIdentity:
    """
    Resolve tenant_id and unified user claims (is_platform_admin, phone) from JWT Bearer token.
    Prevents spoofing when X-Tenant-ID is provided alongside JWT.
    """
    auth_header = request.headers.get("Authorization", "").strip()
    raw_tenant_header = request.headers.get("X-Tenant-ID", "").strip()

    header_tenant_id: str | None = None
    if raw_tenant_header:
        header_tenant_id = _validate_uuid(raw_tenant_header, "هدر X-Tenant-ID")

    if auth_header:
        if not auth_header.lower().startswith("bearer "):
            raise GatewayAuthError(
                "فرمت هدر Authorization باید Bearer <token> باشد.",
                status_code=401,
            )
        token = auth_header.split(" ", 1)[1].strip()
        try:
            claims = jwt.decode(
                token,
                settings.JWT_SECRET_KEY,
                algorithms=[settings.JWT_ALGORITHM],
            )
        except jwt.ExpiredSignatureError as exc:
            raise GatewayAuthError("توکن احراز هویت منقضی شده است.", status_code=401) from exc
        except jwt.InvalidTokenError as exc:
            raise GatewayAuthError("توکن احراز هویت نامعتبر است.", status_code=401) from exc

        is_platform_admin = bool(claims.get("is_platform_admin", False))
        claim_tenant = claims.get("tenant_id") or claims.get("tenant")
        jwt_tenant_id = (
            _validate_uuid(str(claim_tenant), "Claim شناسه مستأجر در JWT")
            if claim_tenant
            else None
        )
        raw_tenant_ids = claims.get("tenant_ids") or []
        allowed_tenants: set[str] = set()
        if jwt_tenant_id:
            allowed_tenants.add(jwt_tenant_id)
        if isinstance(raw_tenant_ids, list):
            for raw_tid in raw_tenant_ids:
                if raw_tid:
                    allowed_tenants.add(
                        _validate_uuid(str(raw_tid), "Claim لیست کلینیک‌ها در JWT")
                    )

        if header_tenant_id and not is_platform_admin and allowed_tenants and header_tenant_id not in allowed_tenants:
            raise GatewayAuthError(
                "هدر X-Tenant-ID با شناسه مستأجر داخل توکن مطابقت ندارد.",
                status_code=403,
            )

        if require_tenant:
            if not is_platform_admin and not allowed_tenants:
                raise GatewayAuthError(
                    "شما هنوز کلینیکی برای مدیریت ثبت نکرده‌اید.",
                    status_code=403,
                )
            resolved_tenant = (
                header_tenant_id
                if (header_tenant_id and (is_platform_admin or header_tenant_id in allowed_tenants))
                else (jwt_tenant_id or header_tenant_id)
            )
            if not resolved_tenant:
                raise GatewayAuthError(
                    "شناسه مستأجر (tenant_id) در توکن یا هدر یافت نشد.",
                    status_code=403,
                )
        else:
            resolved_tenant = (
                header_tenant_id
                if (header_tenant_id and (is_platform_admin or not allowed_tenants or header_tenant_id in allowed_tenants))
                else (jwt_tenant_id or header_tenant_id)
            )

        return TenantIdentity(
            tenant_id=resolved_tenant,
            user_id=str(claims.get("sub") or claims.get("user_id") or "") or None,
            is_platform_admin=is_platform_admin,
            phone=str(claims.get("phone") or "").strip() or None,
            auth_source="jwt",
        )

    if require_auth or (require_tenant and settings.GATEWAY_REQUIRE_JWT):
        raise GatewayAuthError(
            "احراز هویت با توکن Bearer برای دسترسی به این مسیر الزامی است.",
            status_code=401,
        )

    if require_tenant and not header_tenant_id:
        raise GatewayAuthError(
            "هدر X-Tenant-ID برای دسترسی به این منبع الزامی است.",
            status_code=403,
        )

    return TenantIdentity(
        tenant_id=header_tenant_id,
        auth_source="header" if header_tenant_id else "anonymous",
    )


def require_platform_admin(identity: TenantIdentity) -> None:
    """Enforce platform_admin privilege (is_platform_admin == True)."""
    if identity.auth_source != "jwt":
        raise GatewayAuthError(
            "احراز هویت با توکن Bearer برای دسترسی به این مسیر الزامی است.",
            status_code=401,
        )
    if not identity.is_platform_admin:
        raise GatewayAuthError(
            "دسترسی به این بخش فقط برای ادمین کل پلتفرم مجاز است.",
            status_code=403,
        )
