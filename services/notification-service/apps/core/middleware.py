"""Middleware for extracting X-Tenant-ID and X-Correlation-ID headers."""

import uuid
from django.http import JsonResponse

from apps.core.context import (
    reset_current_correlation_id,
    reset_current_tenant_id,
    set_current_correlation_id,
    set_current_tenant_id,
)


def _parse_uuid(raw_value: str | None) -> uuid.UUID | None:
    if not raw_value:
        return None
    return uuid.UUID(str(raw_value).strip())


class TenantContextMiddleware:
    """Propagates validated tenant_id and correlation_id into request & ContextVars."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        raw_correlation = request.headers.get("X-Correlation-ID")
        try:
            correlation_id = _parse_uuid(raw_correlation) or uuid.uuid4()
        except ValueError:
            correlation_id = uuid.uuid4()

        raw_tenant = request.headers.get("X-Tenant-ID")
        tenant_id = None
        if raw_tenant is not None and raw_tenant.strip() != "":
            try:
                tenant_id = _parse_uuid(raw_tenant)
            except ValueError:
                return JsonResponse(
                    {"detail": "هدر X-Tenant-ID باید یک UUID معتبر باشد."},
                    status=400,
                )

        request.tenant_id = tenant_id
        request.correlation_id = correlation_id

        tenant_token = set_current_tenant_id(tenant_id)
        corr_token = set_current_correlation_id(correlation_id)
        try:
            response = self.get_response(request)
        finally:
            reset_current_tenant_id(tenant_token)
            reset_current_correlation_id(corr_token)

        response["X-Correlation-ID"] = str(correlation_id)
        return response
