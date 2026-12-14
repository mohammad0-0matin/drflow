"""Django settings for notification-service."""

import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent

load_dotenv(BASE_DIR / ".env")
load_dotenv(BASE_DIR.parent.parent / ".env")


def _env_bool(key: str, default: bool = False) -> bool:
    val = os.getenv(key)
    if val is None:
        return default
    return val.strip().lower() in {"1", "true", "yes", "on"}


SECRET_KEY = os.getenv(
    "NOTIFICATION_SERVICE_SECRET_KEY",
    os.getenv("DJANGO_SECRET_KEY", "dev-insecure-notification-service-key"),
)
DEBUG = _env_bool("NOTIFICATION_SERVICE_DEBUG", _env_bool("DEBUG", True))

ALLOWED_HOSTS = [
    h.strip()
    for h in os.getenv(
        "NOTIFICATION_SERVICE_ALLOWED_HOSTS",
        "localhost,127.0.0.1,notification-service",
    ).split(",")
    if h.strip()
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
    "apps.notifications.apps.NotificationsConfig",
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

# Dedicated PostgreSQL Database Configuration (notification_db only)
DB_ENGINE = os.getenv("NOTIFICATION_DB_ENGINE", "django.db.backends.postgresql")
if DB_ENGINE == "django.db.backends.sqlite3":
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": os.getenv("NOTIFICATION_SQLITE_PATH", str(BASE_DIR / "db.sqlite3")),
        }
    }
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.postgresql",
            "NAME": os.getenv("NOTIFICATION_DB_NAME", "notification_db"),
            "USER": os.getenv("NOTIFICATION_DB_USER", "drflow_notification"),
            "PASSWORD": os.getenv("NOTIFICATION_DB_PASSWORD", "drflow_notification_secret"),
            "HOST": os.getenv("NOTIFICATION_DB_HOST", "postgres-notification"),
            "PORT": os.getenv("NOTIFICATION_DB_PORT", "5435"),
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
SERVICE_NAME = "notification-service"
RABBITMQ_URL = os.getenv(
    "RABBITMQ_URL",
    "amqp://drflow:drflow_rabbit_secret@rabbitmq:5672/drflow_vhost",
)
RABBITMQ_EXCHANGE = os.getenv("RABBITMQ_EXCHANGE", "drflow.events")
RABBITMQ_DLX_EXCHANGE = os.getenv("RABBITMQ_DLX_EXCHANGE", "drflow.dlx")
RABBITMQ_QUEUE_NAME = os.getenv(
    "NOTIFICATION_SERVICE_QUEUE", "notification.events.queue"
)
RABBITMQ_DLQ_NAME = os.getenv(
    "NOTIFICATION_SERVICE_DLQ", "notification.events.dlq"
)
EVENT_PUBLISHER_ENABLED = _env_bool("EVENT_PUBLISHER_ENABLED", True)

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "structured": {
            "format": "[%(asctime)s] %(levelname)s %(name)s service=notification-service %(message)s"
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
