# دیاگرام جریان فعالیت‌ها (Sequence Diagrams) و راهنمای اجرا (Runbook)

این سند جریان تعامل سرتاسری سناریوهای اصلی **DrFlow** و دستورالعمل اجرای سامانه و تست‌ها را ارائه می‌دهد.

---

## ۱. سناریوی اصلی: ثبت مراجعه تا ارسال یادآور، تایید با `token_code` و محاسبه ROI

```mermaid
sequenceDiagram
    autonumber
    actor Admin as "ادمین / اپراتور کلینیک"
    actor Patient as "بیمار (پورتال عمومی)"
    participant GW as "API Gateway"
    participant RE as "retention-engine-service"
    participant RMQ as "RabbitMQ (drflow.events)"
    participant NS as "notification-service"
    participant TS as "tenant-subscription-service"

    Admin->>GW: "POST /api/visits/ (X-Tenant-ID)"
    GW->>RE: "Forward + X-Correlation-ID"
    RE-->>Admin: "ایجاد FollowUpSchedule با token_code یکتا"

    Admin->>GW: "POST /api/schedules/process-due/ (X-Tenant-ID)"
    GW->>RE: "Forward"
    RE->>RMQ: "Publish retention.reminder_due (on_commit)"
    RE-->>Admin: "queued_count = 1"

    RMQ->>NS: "Consume retention.reminder_due (Idempotent)"
    NS->>NS: "بررسی اشتراک، سهمیه و opted_out -> ثبت MessageDispatch + DeliveryLog"
    NS->>RMQ: "Publish notification.dispatched"

    RMQ->>RE: "Consume notification.dispatched -> تغییر وضعیت به sent"
    RMQ->>TS: "Consume notification.dispatched -> افزایش used_quota اشتراک"

    Patient->>GW: "GET /api/public/followups/{token_code}/"
    GW->>RE: "نمایش جزئیات یادآور و کد تخفیف"
    Patient->>GW: "POST /api/public/followups/{token_code}/confirm/"
    GW->>RE: "تبدیل به ReturnConversion (status=converted)"
    RE->>RMQ: "Publish retention.conversion_recorded"

    Admin->>GW: "GET /api/analytics/roi/ (X-Tenant-ID)"
    GW->>RE: "محاسبه نرخ تبدیل، درآمد، سود خالص و درصد ROI"
```

---

## ۲. سناریوی تعلیق اشتراک و لغو اشتراک مخاطب (`Opt-Out`)

```mermaid
sequenceDiagram
    autonumber
    actor Admin as "ادمین سازمان"
    actor Patient as "مخاطب (صفحه لغو اشتراک)"
    participant GW as "API Gateway"
    participant TS as "tenant-subscription-service"
    participant RMQ as "RabbitMQ (drflow.events)"
    participant RE as "retention-engine-service"
    participant NS as "notification-service"

    Admin->>GW: "POST /api/subscriptions/{id}/suspend/"
    GW->>TS: "Forward + X-Tenant-ID"
    TS->>RMQ: "Publish subscription.suspended"
    RMQ->>RE: "Pause pending/queued schedules -> paused"
    RMQ->>NS: "Block queued dispatches -> blocked"

    Patient->>GW: "POST /api/public/unsubscribe/{token}/"
    GW->>NS: "Forward"
    NS->>NS: "تنظیم opted_out=True و مسدودسازی ارسال‌های باز"
    NS->>RMQ: "Publish notification.unsubscribed"
    RMQ->>RE: "تنظیم opted_out=True روی Patient و لغو زمان‌بندی‌های باز"
```

---

## ۳. راهنمای سریع اجرا با Docker Compose (Runbook)

### الف) راه‌اندازی کل سامانه
```bash
cp .env.example .env
docker compose up --build -d
```

پس از اجرا، ۱۲ سرویس زیر در شبکه داخلی `drflow-internal` فعال می‌شوند:
- **رابط کاربری RTL**: `http://localhost:3000` (`frontend`)
- **API Gateway**: `http://localhost:8000` (`api-gateway`) — سلامت تجمیعی: `/api/gateway/services-health/`
- **میکروسرویس‌ها**:
  - `tenant-subscription-service` (`http://localhost:8001`) + `tenant-subscription-consumer`
  - `retention-engine-service` (`http://localhost:8002`) + `retention-engine-consumer`
  - `notification-service` (`http://localhost:8003`) + `notification-consumer`
- **زیرساخت داده و پیام**:
  - `rabbitmq` (`5672`, Management UI: `http://localhost:15672`)
  - `postgres-tenant` (`5433`, `tenant_subscription_db`)
  - `postgres-retention` (`5434`, `retention_engine_db`)
  - `postgres-notification` (`5435`, `notification_db`)

### ب) اجرای تست‌های واحد و یکپارچه در محیط توسعه

```bash
# 1. تست‌های tenant-subscription-service (15 tests)
cd services/tenant-subscription-service
TENANT_DB_ENGINE=django.db.backends.sqlite3 .venv/bin/python manage.py test -v 2

# 2. تست‌های retention-engine-service (17 tests)
cd ../retention-engine-service
RETENTION_DB_ENGINE=django.db.backends.sqlite3 .venv/bin/python manage.py test -v 2

# 3. تست‌های notification-service (16 tests)
cd ../notification-service
NOTIFICATION_DB_ENGINE=django.db.backends.sqlite3 .venv/bin/python manage.py test -v 2

# 4. تست‌های API Gateway (6 tests)
cd ../../gateway
.venv/bin/pytest -v

# 5. تست‌ها و بیلد تولید Frontend (4 tests + vite build)
cd ../frontend
npm test && npm run build
```
