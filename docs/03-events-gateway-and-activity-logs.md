# معیارهای ۴ و ۵: رویدادهای RabbitMQ، API Gateway و لاگ فعالیت‌ها

این سند دیاگرام جریان رویدادهای غیرهمزمان و مکانیزم Idempotency (معیار ۴) و معماری فناوری `API Gateway`، `RabbitMQ` و مشاهده‌پذیری لاگ فعالیت‌ها (معیار ۵) را مستند می‌کند.

---

## ۱. دیاگرام جریان Eventها، Exchange، Queue و DLQ (معیار ۴)

تمام ارتباطات بین میکروسرویس‌ها از طریق Topic Exchange با نام `drflow.events` (`durable=True`) و Dead-Letter Exchange با نام `drflow.dlx` انجام می‌شود:

```mermaid
flowchart LR
    TS["tenant-subscription-service"] -->|"tenant.created\nsubscription.activated\nsubscription.suspended"| EX(("Topic Exchange\ndrflow.events"))
    RE["retention-engine-service"] -->|"retention.reminder_due\nretention.conversion_recorded"| EX
    NS["notification-service"] -->|"notification.dispatched\nnotification.failed\nnotification.unsubscribed"| EX

    EX -->|"notification.dispatched\nnotification.failed"| Q1["tenant_subscription.events.queue"]
    EX -->|"tenant.created\nsubscription.*\nnotification.*\npatient.opted_out"| Q2["retention.events.queue"]
    EX -->|"tenant.created\nsubscription.*\nretention.reminder_due"| Q3["notification.events.queue"]

    Q1 --> TS_C["Consumer: tenant-subscription"]
    Q2 --> RE_C["Consumer: retention-engine"]
    Q3 --> NS_C["Consumer: notification-service"]

    Q1 -.->|"Poison / Nack"| DLX(("drflow.dlx"))
    Q2 -.->|"Poison / Nack"| DLX
    Q3 -.->|"Poison / Nack"| DLX
    DLX --> DLQ["*.events.dlq"]
```

---

## ۲. ماتریس کامل تولیدکننده و مصرف‌کننده رویدادها

| نام رویداد (`event_type`) | تولیدکننده (Producer) | مصرف‌کنندگان (Consumers) | تاثیر دامنه‌ای و Idempotency |
| :--- | :--- | :--- | :--- |
| `tenant.created` | `tenant-subscription-service` | `retention-engine-service`, `notification-service` | ساخت تصویر اولیه سازمان در `TenantSnapshot` |
| `subscription.activated` | `tenant-subscription-service` | `retention-engine-service`, `notification-service` | همگام‌سازی سهمیه و بازگرداندن زمان‌بندی‌های `paused` به `pending` |
| `subscription.suspended` | `tenant-subscription-service` | `retention-engine-service`, `notification-service` | توقف (`paused`) زمان‌بندی‌های باز و مسدود کردن (`blocked`) ارسال‌های در صف |
| `retention.reminder_due` | `retention-engine-service` | `notification-service` | ساخت `MessageDispatch`، رندر متن فارسی، بررسی `opted_out`/اشتراک و ارسال |
| `retention.conversion_recorded` | `retention-engine-service` | (رویداد تحلیلی قابل مصرف در سرویس‌های آتی) | ثبت بازگشت موفق بیمار از طریق `token_code` |
| `notification.dispatched` | `notification-service` | `tenant-subscription-service`, `retention-engine-service` | افزایش `used_quota` در اشتراک و تغییر وضعیت زمان‌بندی به `sent` |
| `notification.failed` | `notification-service` | `tenant-subscription-service`, `retention-engine-service` | ثبت خطا در `last_error` زمان‌بندی و لاگ فعالیت بدون کسر سهمیه |
| `notification.unsubscribed` / `patient.opted_out` | `notification-service` | `retention-engine-service` | فعال‌سازی `opted_out=True` برای بیمار و لغو (`cancelled`) زمان‌بندی‌های باز |

---

## ۳. ساختار Envelope رویداد و تضمین Idempotency

تمامی پیام‌ها در ماژول `apps/events/contracts.py` هر سرویس با ساختار استاندارد زیر تولید می‌شوند:

```json
{
  "event_id": "4c6e8a0b-3d5f-4791-a234-567890abcdef",
  "event_type": "retention.reminder_due",
  "event_version": "1.0",
  "tenant_id": "11111111-2222-4333-8444-555555555555",
  "correlation_id": "d3e4f5a6-b7c8-4901-a234-567890abcdef",
  "timestamp": "2026-12-10T06:15:00Z",
  "producer": "retention-engine-service",
  "payload": {}
}
```

### الگوریتم Idempotency در Consumer (`apps/events/consumer.py`):
1. پس از دریافت پیام و اعتبارسنجی فیلدهای `event_id`, `event_type`, `tenant_id`, `payload` (در صورت نامعتبر بودن پیام، `InvalidEventError` صادر و پیام به DLQ فرستاده می‌شود)، یک تراکنش اتمیک دیتابیس (`with transaction.atomic():`) باز می‌شود.
2. وجود `event_id` در جدول محلی `processed_events` بررسی و رکورد آن ایجاد می‌شود (با پوشش `IntegrityError` در شرایط هم‌زمانی).
3. اگر `event_id` قبلاً ثبت شده باشد، وضعیت `"duplicate"` برگردانده شده و پیام بدون تکرار عملیات دامنه‌ای `Ack` می‌شود.
4. برای انتشار امن، سرویس‌ها از `transaction.on_commit(...)` استفاده می‌کنند تا در صورت Rollback تراکنش دیتابیس، هیچ رویدادی منتشر نشود.

---

## ۴. فناوری API Gateway و لاگ فعالیت‌ها (معیار ۵)

### الف) انتخاب فناوری API Gateway ([gateway/](file:///home/matin/Projects/drflow/gateway/README.md))
- **پشته فنی**: `FastAPI` + `Uvicorn` + `httpx.AsyncClient` + `PyJWT`
- **دلایل انتخاب**:
  - پراکسی معکوس ناهمگام (`Async I/O`) با سربار کم و مدیریت Timeout (`504`) و عدم دسترسی سرویس (`502`).
  - اعتبارسنجی متمرکز توکن Bearer (`JWT`) و هدر `X-Tenant-ID` در [auth.py](file:///home/matin/Projects/drflow/gateway/app/auth.py) برای جلوگیری از جعل مستأجر.
  - تولید/انتشار خودکار `X-Correlation-ID` روی تمام درخواست‌ها و پاسخ‌ها در [main.py](file:///home/matin/Projects/drflow/gateway/app/main.py).
  - پایش تجمیعی سلامت سرویس‌ها از طریق `GET /api/gateway/services-health/`.

### ب) مشاهده‌پذیری و لاگ فعالیت‌ها (`Activity Logs`)
ردیابی سرتاسری در دو سطح انجام می‌شود و در صفحه [ActivityLogsPage.tsx](file:///home/matin/Projects/drflow/frontend/src/pages/admin/ActivityLogsPage.tsx) قابل مشاهده است:
1. **لاگ‌های API Gateway** ([activity_log.py](file:///home/matin/Projects/drflow/gateway/app/activity_log.py)): ثبت متد، مسیر، سرویس مقصد، کد وضعیت HTTP، مدت‌زمان پاسخ (ms)، `tenant_id` و `correlation_id` در حافظه و فایل ساختاریافته `/app/logs/gateway_activity.jsonl`، قابل مشاهده با `GET /api/gateway/activity-logs/`.
2. **لاگ‌های دامنه‌ای و رویدادی سرویس‌ها** (`ActivityLog` در هر ۳ دیتابیس): ثبت عملیات حساس (ساخت مستأجر، تغییر وضعیت اشتراک، ثبت مراجعه، سررسید، ارسال/خطای پیام، لغو اشتراک و رویدادهای مصرف‌شده) همراه با `tenant_id`، `correlation_id` و `event_id`، قابل مشاهده از طریق `GET /api/tenant-service/activity-logs/`، `GET /api/retention-service/activity-logs/` و `GET /api/notification-service/activity-logs/`.
