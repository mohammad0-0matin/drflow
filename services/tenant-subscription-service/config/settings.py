"""Django settings for tenant-subscription-service."""

import os
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent

# Load .env from service dir or workspace root if present
load_dotenv(BASE_DIR / ".env")
load_dotenv(BASE_DIR.parent.parent / ".env")


def _env_bool(key: str, default: bool = False) -> bool:
    val = os.getenv(key)
    if val is None:
        return default
    return val.strip().lower() in {"1", "true", "yes", "on"}


def _parse_database_url(raw_url: str) -> dict:
    parsed = urlparse(raw_url)
    query = parse_qs(parsed.query)
    options = {}
    if "sslmode" in query and query["sslmode"]:
        options["sslmode"] = query["sslmode"][0]
    cfg = {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": unquote(parsed.path.lstrip("/")),
        "USER": unquote(parsed.username or ""),
        "PASSWORD": unquote(parsed.password or ""),
        "HOST": parsed.hostname or "localhost",
        "PORT": str(parsed.port or 5432),
        "CONN_MAX_AGE": int(os.getenv("DB_CONN_MAX_AGE", "60")),
    }
    if options:
        cfg["OPTIONS"] = options
    return cfg


SECRET_KEY = os.getenv(
    "TENANT_SERVICE_SECRET_KEY",
    os.getenv("DJANGO_SECRET_KEY", "dev-insecure-tenant-subscription-key"),
)
DEBUG = _env_bool("TENANT_SERVICE_DEBUG", _env_bool("DEBUG", True))

_raw_hosts = os.getenv(
    "TENANT_SERVICE_ALLOWED_HOSTS",
    os.getenv(
        "ALLOWED_HOSTS",
        "localhost,127.0.0.1,tenant-subscription-service,.koyeb.app,.onrender.com",
    ),
)
ALLOWED_HOSTS = [h.strip() for h in _raw_hosts.split(",") if h.strip()]

CORS_ALLOWED_ORIGINS = [
    o.strip()
    for o in os.getenv("CORS_ALLOWED_ORIGINS", "").split(",")
    if o.strip()
]

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "rest_framework",
    "apps.core.apps.CoreConfig",
    "apps.accounts.apps.AccountsConfig",
    "apps.tenants.apps.TenantsConfig",
    "apps.subscriptions.apps.SubscriptionsConfig",
    "apps.events.apps.EventsConfig",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "apps.core.middleware.TenantContextMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

# Dedicated PostgreSQL Database Configuration (tenant_subscription_db only)
DB_ENGINE = os.getenv("TENANT_DB_ENGINE", "django.db.backends.postgresql")
_db_url = os.getenv("TENANT_DATABASE_URL") or os.getenv("DATABASE_URL")
if DB_ENGINE == "django.db.backends.sqlite3":
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": os.getenv("TENANT_SQLITE_PATH", str(BASE_DIR / "db.sqlite3")),
        }
    }
elif _db_url:
    DATABASES = {"default": _parse_database_url(_db_url)}
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.postgresql",
            "NAME": os.getenv("TENANT_DB_NAME", "tenant_subscription_db"),
            "USER": os.getenv("TENANT_DB_USER", "drflow_tenant"),
            "PASSWORD": os.getenv("TENANT_DB_PASSWORD", "drflow_tenant_secret"),
            "HOST": os.getenv("TENANT_DB_HOST", "postgres-tenant"),
            "PORT": os.getenv("TENANT_DB_PORT", "5433"),
            "CONN_MAX_AGE": int(os.getenv("DB_CONN_MAX_AGE", "60")),
        }
    }

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "fa-ir"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

REST_FRAMEWORK = {
    "DEFAULT_RENDERER_CLASSES": [
        "rest_framework.renderers.JSONRenderer",
        "rest_framework.renderers.BrowsableAPIRenderer",
    ],
    "DEFAULT_PARSER_CLASSES": [
        "rest_framework.parsers.JSONParser",
    ],
    "DEFAULT_PAGINATION_CLASS": "rest_framework.pagination.PageNumberPagination",
    "PAGE_SIZE": 25,
}

# RabbitMQ Event Bus Settings
SERVICE_NAME = "tenant-subscription-service"
RABBITMQ_URL = os.getenv(
    "RABBITMQ_URL",
    "amqp://drflow:drflow_rabbit_secret@rabbitmq:5672/drflow_vhost",
)
RABBITMQ_EXCHANGE = os.getenv("RABBITMQ_EXCHANGE", "drflow.events")
RABBITMQ_DLX_EXCHANGE = os.getenv("RABBITMQ_DLX_EXCHANGE", "drflow.dlx")
RABBITMQ_QUEUE_NAME = os.getenv(
    "TENANT_SERVICE_QUEUE", "tenant_subscription.events.queue"
)
RABBITMQ_DLQ_NAME = os.getenv(
    "TENANT_SERVICE_DLQ", "tenant_subscription.events.dlq"
)
EVENT_PUBLISHER_ENABLED = _env_bool("EVENT_PUBLISHER_ENABLED", True)

# JWT Configuration (shared signing secret with API Gateway)
JWT_SECRET_KEY = os.getenv(
    "JWT_SECRET_KEY", "change_me_to_a_strong_random_secret_in_production"
)
JWT_ALGORITHM = os.getenv("JWT_ALGORITHM", "HS256")
JWT_ACCESS_TTL_SECONDS = int(os.getenv("JWT_ACCESS_TTL_SECONDS", "86400"))

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "structured": {
            "format": "[%(asctime)s] %(levelname)s %(name)s service=tenant-subscription-service %(message)s"
        }
    },
    "handlers": {
        "console": {
            "class": "logging.StreamHandler",
            "formatter": "structured",
        }
    },
    "root": {
        "handlers": ["console"],
        "level": os.getenv("LOG_LEVEL", "INFO"),
    },
}
