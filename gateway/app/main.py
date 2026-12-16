"""FastAPI application implementing the DrFlow API Gateway reverse proxy."""

from contextlib import asynccontextmanager
import logging
import time
import uuid
import httpx
from fastapi import FastAPI, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response

from app.activity_log import activity_store
from app.auth import GatewayAuthError, require_platform_admin, resolve_identity
from app.config import settings
from app.routing import resolve_route

logger = logging.getLogger("drflow.gateway")

HOP_BY_HOP_HEADERS = {
    "connection",
    "keep-alive",
    "proxy-authenticate",
    "proxy-authorization",
    "te",
    "trailers",
    "transfer-encoding",
    "upgrade",
    "host",
    "content-length",
}


def _resolve_correlation_id(request: Request) -> str:
    raw = request.headers.get("X-Correlation-ID", "").strip()
    if raw:
        try:
            return str(uuid.UUID(raw))
        except ValueError:
            pass
    return str(uuid.uuid4())


@asynccontextmanager
async def lifespan(app: FastAPI):
    activity_store.configure(
        max_entries=settings.ACTIVITY_LOG_MAX_ENTRIES,
        log_file=settings.ACTIVITY_LOG_FILE,
    )
    if getattr(app.state, "http_client", None) is None:
        app.state.http_client = httpx.AsyncClient(
            timeout=settings.UPSTREAM_TIMEOUT_SECONDS
        )
        app.state.owns_client = True
    try:
        yield
    finally:
        if getattr(app.state, "owns_client", False) and app.state.http_client:
            await app.state.http_client.aclose()


app = FastAPI(
    title="DrFlow API Gateway",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ALLOWED_ORIGINS,
    allow_origin_regex=settings.CORS_ALLOW_ORIGIN_REGEX,
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["X-Correlation-ID", "X-Gateway-Service"],
)


@app.get("/health/")
@app.get("/api/health/")
async def health():
    return {
        "status": "ok",
        "service": settings.SERVICE_NAME,
    }


def _require_platform_admin(request: Request, correlation_id: str) -> JSONResponse | None:
    """Reject access unless caller holds a JWT with is_platform_admin=True."""
    try:
        identity = resolve_identity(request, require_tenant=False, require_auth=True)
        require_platform_admin(identity)
    except GatewayAuthError as exc:
        return JSONResponse(
            status_code=exc.status_code,
            content={"detail": exc.detail, "correlation_id": correlation_id},
            headers={"X-Correlation-ID": correlation_id},
        )
    return None


@app.get("/api/gateway/services-health/")
async def services_health(request: Request):
    """Aggregate health status from all 3 downstream microservices."""
    correlation_id = _resolve_correlation_id(request)
    auth_error = _require_platform_admin(request, correlation_id)
    if auth_error is not None:
        return auth_error
    client: httpx.AsyncClient = request.app.state.http_client
    targets = {
        "tenant-subscription-service": f"{settings.TENANT_SERVICE_URL}/api/health/",
        "retention-engine-service": f"{settings.RETENTION_SERVICE_URL}/api/health/",
        "notification-service": f"{settings.NOTIFICATION_SERVICE_URL}/api/health/",
    }

    results = {}
    all_ok = True
    for name, url in targets.items():
        try:
            resp = await client.get(
                url, headers={"X-Correlation-ID": correlation_id}
            )
            body = resp.json() if resp.headers.get("content-type", "").startswith("application/json") else {}
            healthy = resp.status_code == 200 and body.get("status") == "ok"
            if not healthy:
                all_ok = False
            results[name] = {
                "status": "ok" if healthy else "degraded",
                "http_status": resp.status_code,
                "detail": body,
            }
        except httpx.RequestError as exc:
            all_ok = False
            results[name] = {
                "status": "unreachable",
                "http_status": 503,
                "error": str(exc),
            }

    return JSONResponse(
        status_code=200 if all_ok else 503,
        content={
            "gateway": "ok",
            "status": "ok" if all_ok else "degraded",
            "correlation_id": correlation_id,
            "services": results,
        },
        headers={"X-Correlation-ID": correlation_id},
    )


@app.get("/api/gateway/activity-logs/")
async def gateway_activity_logs(
    request: Request,
    tenant_id: str | None = Query(default=None),
    correlation_id: str | None = Query(default=None),
    target_service: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=500),
):
    """Expose Gateway request & proxy activity logs for observability."""
    req_correlation_id = _resolve_correlation_id(request)
    auth_error = _require_platform_admin(request, req_correlation_id)
    if auth_error is not None:
        return auth_error
    header_tenant = request.headers.get("X-Tenant-ID")
    effective_tenant = tenant_id or header_tenant
    logs = activity_store.list_entries(
        tenant_id=effective_tenant,
        correlation_id=correlation_id,
        target_service=target_service,
        limit=limit,
    )
    return {
        "count": len(logs),
        "results": logs,
    }


@app.api_route(
    "/{full_path:path}",
    methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
)
async def proxy_request(request: Request, full_path: str):
    """Validate headers, inject correlation/tenant headers, proxy to upstream, and record activity log."""
    started = time.perf_counter()
    correlation_id = _resolve_correlation_id(request)
    path = "/" + full_path
    service_hint = request.query_params.get("service")
    route = resolve_route(path, service_hint=service_hint, method=request.method)

    if route is None:
        duration_ms = (time.perf_counter() - started) * 1000
        activity_store.record(
            method=request.method,
            path=path,
            target_service="unknown",
            status_code=404,
            duration_ms=duration_ms,
            correlation_id=correlation_id,
            error="Route not found",
        )
        return JSONResponse(
            status_code=404,
            content={
                "detail": "مسیر درخواستی در API Gateway تعریف نشده است.",
                "correlation_id": correlation_id,
            },
            headers={"X-Correlation-ID": correlation_id},
        )

    try:
        identity = resolve_identity(
            request,
            require_tenant=route.require_tenant,
            require_auth=route.require_auth,
        )
        if route.require_platform_admin:
            require_platform_admin(identity)
    except GatewayAuthError as exc:
        duration_ms = (time.perf_counter() - started) * 1000
        activity_store.record(
            method=request.method,
            path=path,
            target_service=route.service_name,
            status_code=exc.status_code,
            duration_ms=duration_ms,
            correlation_id=correlation_id,
            error=exc.detail,
        )
        return JSONResponse(
            status_code=exc.status_code,
            content={"detail": exc.detail, "correlation_id": correlation_id},
            headers={"X-Correlation-ID": correlation_id},
        )

    excluded_req_headers = HOP_BY_HOP_HEADERS | {
        "x-correlation-id",
        "x-tenant-id",
        "x-user-id",
        "x-user-role",
        "x-user-is-platform-admin",
        "x-user-phone",
    }
    upstream_headers = {
        k: v
        for k, v in request.headers.items()
        if k.lower() not in excluded_req_headers
    }
    upstream_headers["X-Correlation-ID"] = correlation_id
    if identity.tenant_id:
        upstream_headers["X-Tenant-ID"] = identity.tenant_id
    if identity.user_id:
        upstream_headers["X-User-ID"] = identity.user_id
    if identity.auth_source == "jwt":
        upstream_headers["X-User-Is-Platform-Admin"] = (
            "true" if identity.is_platform_admin else "false"
        )
    if identity.phone:
        upstream_headers["X-User-Phone"] = identity.phone

    target_url = f"{route.base_url}{route.upstream_path}"
    if request.url.query:
        target_url = f"{target_url}?{request.url.query}"

    body = await request.body()
    client: httpx.AsyncClient = request.app.state.http_client

    try:
        upstream_resp = await client.request(
            method=request.method,
            url=target_url,
            headers=upstream_headers,
            content=body,
        )
    except httpx.TimeoutException as exc:
        duration_ms = (time.perf_counter() - started) * 1000
        activity_store.record(
            method=request.method,
            path=path,
            target_service=route.service_name,
            upstream_url=target_url,
            status_code=504,
            duration_ms=duration_ms,
            correlation_id=correlation_id,
            tenant_id=identity.tenant_id,
            actor_id=identity.user_id,
            error=str(exc),
        )
        return JSONResponse(
            status_code=504,
            content={
                "detail": f"پاسخی از سرویس {route.service_name} در زمان مجاز دریافت نشد.",
                "correlation_id": correlation_id,
            },
            headers={"X-Correlation-ID": correlation_id},
        )
    except httpx.RequestError as exc:
        duration_ms = (time.perf_counter() - started) * 1000
        activity_store.record(
            method=request.method,
            path=path,
            target_service=route.service_name,
            upstream_url=target_url,
            status_code=502,
            duration_ms=duration_ms,
            correlation_id=correlation_id,
            tenant_id=identity.tenant_id,
            actor_id=identity.user_id,
            error=str(exc),
        )
        return JSONResponse(
            status_code=502,
            content={
                "detail": f"خطا در برقراری ارتباط با سرویس {route.service_name}.",
                "correlation_id": correlation_id,
            },
            headers={"X-Correlation-ID": correlation_id},
        )

    duration_ms = (time.perf_counter() - started) * 1000
    activity_store.record(
        method=request.method,
        path=path,
        target_service=route.service_name,
        upstream_url=target_url,
        status_code=upstream_resp.status_code,
        duration_ms=duration_ms,
        correlation_id=correlation_id,
        tenant_id=identity.tenant_id,
        actor_id=identity.user_id,
    )

    excluded_resp_headers = HOP_BY_HOP_HEADERS | {
        "x-correlation-id",
        "x-gateway-service",
    }
    resp_headers = {
        k: v
        for k, v in upstream_resp.headers.items()
        if k.lower() not in excluded_resp_headers
    }
    resp_headers["X-Correlation-ID"] = correlation_id
    resp_headers["X-Gateway-Service"] = route.service_name

    return Response(
        content=upstream_resp.content,
        status_code=upstream_resp.status_code,
        headers=resp_headers,
        media_type=upstream_resp.headers.get("content-type"),
    )
