#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PORT="${PORT:-8000}"

export TENANT_SERVICE_URL="${TENANT_SERVICE_URL:-http://127.0.0.1:8001}"
export RETENTION_SERVICE_URL="${RETENTION_SERVICE_URL:-http://127.0.0.1:8002}"
export NOTIFICATION_SERVICE_URL="${NOTIFICATION_SERVICE_URL:-http://127.0.0.1:8003}"

# راهنما: برای ایزوله‌سازی کامل میکروسرویس‌ها و جلوگیری از تداخل جدول django_migrations
# (اپ مشترک core) روی Neon، متغیرهای TENANT_DATABASE_URL، RETENTION_DATABASE_URL
# و NOTIFICATION_DATABASE_URL را به دیتابیس‌های مجزا در Neon متصل کنید.
TENANT_DB_URL="${TENANT_DATABASE_URL:-${DATABASE_URL:-}}"
RETENTION_DB_URL="${RETENTION_DATABASE_URL:-${DATABASE_URL:-}}"
NOTIFICATION_DB_URL="${NOTIFICATION_DATABASE_URL:-${DATABASE_URL:-}}"

if [[ -n "$TENANT_DB_URL" && "$TENANT_DB_URL" == "$RETENTION_DB_URL" ]]; then
  echo "[DrFlow Cloud] WARNING: TENANT_DATABASE_URL and RETENTION_DATABASE_URL point to the same database!"
  echo "[DrFlow Cloud] Guide: Create separate databases on Neon (tenant_subscription_db, retention_engine_db, notification_db) and set TENANT_DATABASE_URL, RETENTION_DATABASE_URL, NOTIFICATION_DATABASE_URL separately to avoid django_migrations conflicts."
fi

if [[ -z "$NOTIFICATION_DB_URL" ]]; then
  echo "[DrFlow Cloud] WARNING: NOTIFICATION_DATABASE_URL and DATABASE_URL are both empty; notification-service will fall back to local host 'postgres-notification'."
fi

echo "[DrFlow Cloud] Running database migrations..."
DATABASE_URL="$TENANT_DB_URL" python "$ROOT_DIR/services/tenant-subscription-service/manage.py" migrate --noinput
DATABASE_URL="$RETENTION_DB_URL" python "$ROOT_DIR/services/retention-engine-service/manage.py" migrate --noinput
DATABASE_URL="$NOTIFICATION_DB_URL" python "$ROOT_DIR/services/notification-service/manage.py" migrate --noinput

echo "[DrFlow Cloud] Starting tenant-subscription-service on 127.0.0.1:8001..."
DATABASE_URL="$TENANT_DB_URL" gunicorn config.wsgi:application \
  --chdir "$ROOT_DIR/services/tenant-subscription-service" \
  --bind 127.0.0.1:8001 \
  --workers 1 \
  --threads 2 \
  --timeout 60 &
PID_TENANT=$!

echo "[DrFlow Cloud] Starting retention-engine-service on 127.0.0.1:8002..."
DATABASE_URL="$RETENTION_DB_URL" gunicorn config.wsgi:application \
  --chdir "$ROOT_DIR/services/retention-engine-service" \
  --bind 127.0.0.1:8002 \
  --workers 1 \
  --threads 2 \
  --timeout 60 &
PID_RETENTION=$!

echo "[DrFlow Cloud] Starting notification-service on 127.0.0.1:8003..."
DATABASE_URL="$NOTIFICATION_DB_URL" gunicorn config.wsgi:application \
  --chdir "$ROOT_DIR/services/notification-service" \
  --bind 127.0.0.1:8003 \
  --workers 1 \
  --threads 2 \
  --timeout 60 &
PID_NOTIFICATION=$!

cleanup() {
  echo "[DrFlow Cloud] Shutting down background services..."
  kill "$PID_TENANT" "$PID_RETENTION" "$PID_NOTIFICATION" 2>/dev/null || true
}
trap cleanup EXIT INT TERM

echo "[DrFlow Cloud] Starting API Gateway on 0.0.0.0:$PORT..."
cd "$ROOT_DIR/gateway"
exec uvicorn app.main:app --host 0.0.0.0 --port "$PORT" --workers 1
