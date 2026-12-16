"""Environment-driven configuration for DrFlow API Gateway."""

import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")
load_dotenv(BASE_DIR.parent / ".env")


def _env_bool(key: str, default: bool = False) -> bool:
    val = os.getenv(key)
    if val is None:
        return default
    return val.strip().lower() in {"1", "true", "yes", "on"}


class Settings:
    SERVICE_NAME: str = "api-gateway"
    GATEWAY_PORT: int = int(os.getenv("PORT", os.getenv("GATEWAY_PORT", "8000")))

    TENANT_SERVICE_URL: str = os.getenv(
        "TENANT_SERVICE_URL", "http://tenant-subscription-service:8001"
    ).rstrip("/")
    RETENTION_SERVICE_URL: str = os.getenv(
        "RETENTION_SERVICE_URL", "http://retention-engine-service:8002"
    ).rstrip("/")
    NOTIFICATION_SERVICE_URL: str = os.getenv(
        "NOTIFICATION_SERVICE_URL", "http://notification-service:8003"
    ).rstrip("/")

    UPSTREAM_TIMEOUT_SECONDS: float = float(
        os.getenv("GATEWAY_UPSTREAM_TIMEOUT", "10.0")
    )

    JWT_SECRET_KEY: str = os.getenv(
        "JWT_SECRET_KEY", "change_me_to_a_strong_random_secret_in_production"
    )
    JWT_ALGORITHM: str = os.getenv("JWT_ALGORITHM", "HS256")
    GATEWAY_REQUIRE_JWT: bool = _env_bool("GATEWAY_REQUIRE_JWT", False)

    CORS_ALLOWED_ORIGINS: list[str] = [
        o.strip()
        for o in os.getenv("CORS_ALLOWED_ORIGINS", "*").split(",")
        if o.strip()
    ]
    CORS_ALLOW_ORIGIN_REGEX: str | None = os.getenv(
        "CORS_ALLOW_ORIGIN_REGEX", r"https://.*\.pages\.dev"
    ) or None

    ACTIVITY_LOG_MAX_ENTRIES: int = int(
        os.getenv("GATEWAY_ACTIVITY_LOG_MAX_ENTRIES", "1000")
    )
    ACTIVITY_LOG_FILE: str = os.getenv("GATEWAY_ACTIVITY_LOG_FILE", "")


settings = Settings()
