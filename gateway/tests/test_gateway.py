"""Unit and integration tests for DrFlow FastAPI Gateway two-level access control."""

import json
import uuid
import httpx
import jwt
import pytest
from fastapi.testclient import TestClient

from app.activity_log import activity_store
from app.config import settings
from app.main import app


def _make_token(
    *,
    is_platform_admin: bool = False,
    tenant_id: str | None = None,
    user_id: str | None = None,
    phone: str | None = None,
) -> str:
    payload = {
        "sub": user_id or str(uuid.uuid4()),
        "is_platform_admin": is_platform_admin,
        "tenant_id": tenant_id,
    }
    if phone is not None:
        payload["phone"] = phone
    return jwt.encode(
        payload,
        settings.JWT_SECRET_KEY,
        algorithm=settings.JWT_ALGORITHM,
    )


@pytest.fixture()
def gateway_client():
    captured_requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured_requests.append(request)
        if request.url.path == "/api/health/":
            return httpx.Response(
                200,
                json={"status": "ok", "service": request.url.host, "database": "ok"},
            )
        if request.url.path == "/api/patients/timeout":
            raise httpx.ReadTimeout("Upstream timed out", request=request)
        if request.url.host == "notification-service" and request.url.path == "/api/dispatches/down":
            raise httpx.ConnectError("Connection refused", request=request)

        return httpx.Response(
            200,
            json={
                "upstream_host": request.url.host,
                "upstream_port": request.url.port,
                "upstream_path": request.url.path,
                "query": str(request.url.query),
                "x_tenant_id": request.headers.get("X-Tenant-ID"),
                "x_correlation_id": request.headers.get("X-Correlation-ID"),
                "x_user_id": request.headers.get("X-User-ID"),
                "x_user_is_platform_admin": request.headers.get("X-User-Is-Platform-Admin"),
                "x_user_phone": request.headers.get("X-User-Phone"),
            },
        )

    transport = httpx.MockTransport(handler)
    mock_client = httpx.AsyncClient(transport=transport)
    app.state.http_client = mock_client
    app.state.owns_client = False
    activity_store.clear()

    with TestClient(app) as client:
        yield client, captured_requests


def test_gateway_health(gateway_client):
    client, _ = gateway_client
    for path in ("/health/", "/api/health/"):
        res = client.get(path)
        assert res.status_code == 200
        assert res.json() == {"status": "ok", "service": "api-gateway"}


def test_services_health_requires_platform_admin(gateway_client):
    client, captured = gateway_client
    tenant_id = str(uuid.uuid4())

    # Anonymous -> 401
    assert client.get("/api/gateway/services-health/").status_code == 401

    # Regular users (with or without clinic tenant_id) -> 403
    clinic_user_token = _make_token(is_platform_admin=False, tenant_id=tenant_id)
    plain_user_token = _make_token(is_platform_admin=False, phone="09121112233")
    assert (
        client.get(
            "/api/gateway/services-health/",
            headers={"Authorization": f"Bearer {clinic_user_token}"},
        ).status_code
        == 403
    )
    assert (
        client.get(
            "/api/gateway/services-health/",
            headers={"Authorization": f"Bearer {plain_user_token}"},
        ).status_code
        == 403
    )

    # Platform admin -> 200
    admin_token = _make_token(is_platform_admin=True)
    res = client.get(
        "/api/gateway/services-health/",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "ok"
    assert set(body["services"].keys()) == {
        "tenant-subscription-service",
        "retention-engine-service",
        "notification-service",
    }
    assert len(captured) == 3


def test_routing_to_all_three_microservices_with_unified_access(gateway_client):
    client, captured = gateway_client
    tenant_id = str(uuid.uuid4())
    corr_id = str(uuid.uuid4())

    admin_token = _make_token(is_platform_admin=True)
    clinic_user_token = _make_token(
        is_platform_admin=False, tenant_id=tenant_id, phone="09121002030"
    )
    plain_user_token = _make_token(is_platform_admin=False, phone="09125556677")

    # 1. Tenant & Subscription Service
    # Any logged-in user can POST /api/tenants/ to create their own clinic
    res_create_tenant = client.post(
        "/api/tenants/",
        json={"name": "کلینیک آریا", "slug": "aria"},
        headers={
            "Authorization": f"Bearer {plain_user_token}",
            "X-Correlation-ID": corr_id,
        },
    )
    assert res_create_tenant.status_code == 200
    assert res_create_tenant.json()["upstream_host"] == "tenant-subscription-service"
    assert res_create_tenant.json()["x_correlation_id"] == corr_id
    assert res_create_tenant.headers["X-Gateway-Service"] == "tenant-subscription-service"

    # GET /api/tenants/my/ is accessible for any logged-in user
    res_my_tenant = client.get(
        "/api/tenants/my/",
        headers={"Authorization": f"Bearer {clinic_user_token}"},
    )
    assert res_my_tenant.status_code == 200
    assert res_my_tenant.json()["upstream_host"] == "tenant-subscription-service"

    # GET /api/tenants/ (list all tenants) is platform_admin only
    res_all_tenants = client.get(
        "/api/tenants/",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert res_all_tenants.status_code == 200

    res_sub = client.get(
        "/api/subscriptions/current/",
        headers={"Authorization": f"Bearer {clinic_user_token}"},
    )
    assert res_sub.status_code == 200
    assert res_sub.json()["upstream_host"] == "tenant-subscription-service"
    assert res_sub.json()["x_tenant_id"] == tenant_id
    uuid.UUID(res_sub.headers["X-Correlation-ID"])

    # 2. Retention Engine Service
    res_roi = client.get(
        "/api/analytics/roi/",
        headers={"Authorization": f"Bearer {clinic_user_token}"},
    )
    assert res_roi.status_code == 200
    assert res_roi.json()["upstream_host"] == "retention-engine-service"

    res_my = client.get(
        "/api/appointments/my/",
        headers={"Authorization": f"Bearer {plain_user_token}"},
    )
    assert res_my.status_code == 200
    assert res_my.json()["upstream_host"] == "retention-engine-service"
    assert res_my.json()["x_user_phone"] == "09125556677"

    res_pub_followup = client.get("/api/public/followups/ABC123/")
    assert res_pub_followup.status_code == 200
    assert res_pub_followup.json()["upstream_host"] == "retention-engine-service"

    res_pub_tenants = client.get("/api/public/tenants/")
    assert res_pub_tenants.status_code == 200
    assert res_pub_tenants.json()["upstream_host"] == "retention-engine-service"

    # 3. Notification Service
    res_disp = client.get(
        "/api/dispatches/",
        headers={"Authorization": f"Bearer {clinic_user_token}"},
    )
    assert res_disp.status_code == 200
    assert res_disp.json()["upstream_host"] == "notification-service"

    res_unsub = client.post("/api/public/unsubscribe/TOKEN123/")
    assert res_unsub.status_code == 200
    assert res_unsub.json()["upstream_host"] == "notification-service"

    res_notif_logs = client.get(
        "/api/notification-service/activity-logs/",
        headers={"Authorization": f"Bearer {clinic_user_token}"},
    )
    assert res_notif_logs.status_code == 200
    assert res_notif_logs.json()["upstream_host"] == "notification-service"
    assert res_notif_logs.json()["upstream_path"] == "/api/activity-logs/"
    assert len(captured) == 11


def test_two_level_access_control_and_tenant_isolation(gateway_client):
    client, _ = gateway_client
    tenant_id = str(uuid.uuid4())
    other_tenant = str(uuid.uuid4())

    admin_token = _make_token(is_platform_admin=True)
    clinic_user_token = _make_token(is_platform_admin=False, tenant_id=tenant_id)
    plain_user_token = _make_token(is_platform_admin=False, phone="09129998877")

    # Platform admin only routes reject non-admin users with 403
    for non_admin_token in (clinic_user_token, plain_user_token):
        assert (
            client.get(
                "/api/gateway/activity-logs/",
                headers={"Authorization": f"Bearer {non_admin_token}"},
            ).status_code
            == 403
        )
        assert (
            client.get(
                "/api/tenants/",
                headers={"Authorization": f"Bearer {non_admin_token}"},
            ).status_code
            == 403
        )
        assert (
            client.post(
                "/api/plans/",
                json={"name": "test"},
                headers={"Authorization": f"Bearer {non_admin_token}"},
            ).status_code
            == 403
        )

    # Logged-in users can read plans; only platform_admin can write plans
    assert (
        client.get(
            "/api/plans/",
            headers={"Authorization": f"Bearer {plain_user_token}"},
        ).status_code
        == 200
    )
    assert (
        client.post(
            "/api/plans/",
            json={"name": "pro"},
            headers={"Authorization": f"Bearer {admin_token}"},
        ).status_code
        == 200
    )

    # User without a registered clinic (tenant_id=None) cannot access clinic routes even with X-Tenant-ID
    for clinic_path in (
        "/api/patients/",
        "/api/appointments/",
        "/api/services/",
        "/api/dispatches/",
    ):
        res = client.get(
            clinic_path,
            headers={
                "Authorization": f"Bearer {plain_user_token}",
                "X-Tenant-ID": tenant_id,
            },
        )
        assert res.status_code == 403

    # User with tenant_id spoofing another tenant -> 403
    res_spoof = client.get(
        "/api/patients/",
        headers={
            "Authorization": f"Bearer {clinic_user_token}",
            "X-Tenant-ID": other_tenant,
        },
    )
    assert res_spoof.status_code == 403

    # Unauthenticated on protected route -> 401; malformed JWT -> 401
    assert client.post("/api/tenants/", json={"name": "x"}).status_code == 401
    assert client.get("/api/patients/").status_code == 401
    assert (
        client.get(
            "/api/patients/",
            headers={"Authorization": "Bearer not.a.valid.jwt"},
        ).status_code
        == 401
    )

    # Auth public routes work anonymously and /api/auth/me requires JWT
    assert (
        client.post("/api/auth/otp/request/", json={"phone": "09120000000"}).status_code
        == 200
    )
    assert client.get("/api/auth/me/").status_code == 401
    assert (
        client.get(
            "/api/auth/me/",
            headers={"Authorization": f"Bearer {plain_user_token}"},
        ).status_code
        == 200
    )


def test_upstream_unavailable_and_unknown_route_errors(gateway_client):
    client, _ = gateway_client
    tenant_id = str(uuid.uuid4())
    clinic_user_token = _make_token(is_platform_admin=False, tenant_id=tenant_id)

    # Unknown route -> 404
    res_404 = client.get("/api/nonexistent/")
    assert res_404.status_code == 404
    assert "X-Correlation-ID" in res_404.headers

    # Upstream unreachable -> 502 Bad Gateway
    res_502 = client.get(
        "/api/dispatches/down",
        headers={"Authorization": f"Bearer {clinic_user_token}"},
    )
    assert res_502.status_code == 502
    assert "notification-service" in res_502.json()["detail"]

    # Upstream timeout -> 504 Gateway Timeout
    res_504 = client.get(
        "/api/patients/timeout",
        headers={"Authorization": f"Bearer {clinic_user_token}"},
    )
    assert res_504.status_code == 504
    assert "retention-engine-service" in res_504.json()["detail"]


def test_gateway_activity_logs_recorded_and_filterable(gateway_client, tmp_path):
    log_file = tmp_path / "gateway_activity.jsonl"
    activity_store.configure(max_entries=100, log_file=str(log_file))

    client, _ = gateway_client
    tenant_a = str(uuid.uuid4())
    tenant_b = str(uuid.uuid4())
    corr_a = str(uuid.uuid4())

    admin_token = _make_token(is_platform_admin=True)
    user_a = _make_token(is_platform_admin=False, tenant_id=tenant_a)
    user_b = _make_token(is_platform_admin=False, tenant_id=tenant_b)

    client.get(
        "/api/patients/",
        headers={"Authorization": f"Bearer {user_a}", "X-Correlation-ID": corr_a},
    )
    client.get(
        "/api/dispatches/",
        headers={"Authorization": f"Bearer {user_b}"},
    )

    res_all = client.get(
        "/api/gateway/activity-logs/",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert res_all.status_code == 200
    assert res_all.json()["count"] == 2

    res_filtered = client.get(
        f"/api/gateway/activity-logs/?tenant_id={tenant_a}&target_service=retention-engine-service",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert res_filtered.status_code == 200
    assert res_filtered.json()["count"] == 1
    entry = res_filtered.json()["results"][0]
    assert entry["tenant_id"] == tenant_a
    assert entry["correlation_id"] == corr_a
    assert entry["status_code"] == 200

    # Verify JSONL persistence
    lines = log_file.read_text(encoding="utf-8").strip().splitlines()
    assert len(lines) == 2
    assert json.loads(lines[0])["correlation_id"] == corr_a


def test_multi_clinic_tenant_ids_switching_and_rejection(gateway_client):
    client, captured = gateway_client
    clinic_1 = str(uuid.uuid4())
    clinic_2 = str(uuid.uuid4())
    other_clinic = str(uuid.uuid4())

    token = jwt.encode(
        {
            "sub": str(uuid.uuid4()),
            "is_platform_admin": False,
            "tenant_id": clinic_1,
            "tenant_ids": [clinic_1, clinic_2],
        },
        settings.JWT_SECRET_KEY,
        algorithm=settings.JWT_ALGORITHM,
    )

    # Accessing clinic_2 via X-Tenant-ID succeeds and forwards clinic_2
    res_ok = client.get(
        "/api/patients/",
        headers={"Authorization": f"Bearer {token}", "X-Tenant-ID": clinic_2},
    )
    assert res_ok.status_code == 200
    assert captured[-1].headers.get("X-Tenant-ID") == clinic_2

    # Accessing an unowned clinic is rejected with 403
    res_forbidden = client.get(
        "/api/patients/",
        headers={"Authorization": f"Bearer {token}", "X-Tenant-ID": other_clinic},
    )
    assert res_forbidden.status_code == 403
