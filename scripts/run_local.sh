#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

export TENANT_DB_ENGINE=django.db.backends.sqlite3
export RETENTION_DB_ENGINE=django.db.backends.sqlite3
export NOTIFICATION_DB_ENGINE=django.db.backends.sqlite3
export EVENT_PUBLISHER_ENABLED=False

export TENANT_SERVICE_URL=http://127.0.0.1:8001
export RETENTION_SERVICE_URL=http://127.0.0.1:8002
export NOTIFICATION_SERVICE_URL=http://127.0.0.1:8003

echo "[DrFlow Local] Running migrations & seeding SQLite databases..."
python3 "$ROOT_DIR/scripts/seed_local.py" --sqlite

echo "[DrFlow Local] Starting tenant-subscription-service on http://127.0.0.1:8001..."
"$ROOT_DIR/services/tenant-subscription-service/.venv/bin/python" \
  "$ROOT_DIR/services/tenant-subscription-service/manage.py" runserver 127.0.0.1:8001 --noreload &
PID_TENANT=$!

echo "[DrFlow Local] Starting retention-engine-service on http://127.0.0.1:8002..."
"$ROOT_DIR/services/retention-engine-service/.venv/bin/python" \
  "$ROOT_DIR/services/retention-engine-service/manage.py" runserver 127.0.0.1:8002 --noreload &
PID_RETENTION=$!

echo "[DrFlow Local] Starting notification-service on http://127.0.0.1:8003..."
"$ROOT_DIR/services/notification-service/.venv/bin/python" \
  "$ROOT_DIR/services/notification-service/manage.py" runserver 127.0.0.1:8003 --noreload &
PID_NOTIFICATION=$!

cleanup() {
  echo "[DrFlow Local] Stopping local services..."
  kill "$PID_TENANT" "$PID_RETENTION" "$PID_NOTIFICATION" 2>/dev/null || true
}
trap cleanup EXIT INT TERM

echo "[DrFlow Local] Starting API Gateway on http://127.0.0.1:8000..."
cd "$ROOT_DIR/gateway"
exec "$ROOT_DIR/gateway/.venv/bin/uvicorn" app.main:app --host 127.0.0.1 --port 8000
