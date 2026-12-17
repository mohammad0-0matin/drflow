#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SEED_FILE="$ROOT_DIR/scripts/seed_local.py"

cd "$ROOT_DIR"

echo "[DrFlow Docker Seed] Seeding tenant-subscription-service..."
docker compose cp "$SEED_FILE" tenant-subscription-service:/tmp/seed_local.py
docker compose exec -T tenant-subscription-service python /tmp/seed_local.py --service tenant

echo "[DrFlow Docker Seed] Seeding retention-engine-service..."
docker compose cp "$SEED_FILE" retention-engine-service:/tmp/seed_local.py
docker compose exec -T retention-engine-service python /tmp/seed_local.py --service retention

echo "[DrFlow Docker Seed] Seeding notification-service..."
docker compose cp "$SEED_FILE" notification-service:/tmp/seed_local.py
docker compose exec -T notification-service python /tmp/seed_local.py --service notification

echo ""
echo "============================================================"
echo "DrFlow Docker Seed Complete! Test Credentials & Tokens:"
echo "============================================================"
echo "Platform Admin : phone=09120001111   password=AdminPass123  (/admin)"
echo "Clinic Owner   : phone=09121112233  password=DoctorPass123 (/panel)"
echo "Patient / User : phone=09123334455 password=PatientPass123 (/book, /my-bookings)"
echo "FollowUp Token : ARIA9042K (/followup/ARIA9042K)"
echo "Opt-Out Sample : phone=09129998877  token=UNSUBARIA1042 (/unsubscribe)"
echo "Clinic 1 ID    : 11111111-1111-4111-8111-111111111111 (کلینیک لبخند پارسیان - با پیش‌پرداخت)"
echo "Clinic 2 ID    : 22222222-2222-4222-8222-222222222222 (کلینیک پوست و زیبایی بهار)"
echo "============================================================"
