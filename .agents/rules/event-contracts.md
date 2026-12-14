---
trigger: always_on
description: قراردادهای رسمی رویدادهای RabbitMQ، ساختار Envelope، تولیدکنندگان، مصرف‌کنندگان و نمونه‌های JSON در DrFlow
---

# DrFlow RabbitMQ Event Contracts

تمامی ارتباطات بین میکروسرویس‌های DrFlow از طریق **RabbitMQ** و بر بستر یک **Topic Exchange** با نام `drflow.events` (`durable=True`) انجام می‌شود.

## 1. ساختار استاندارد Envelope رویداد

تمام پیام‌های منتشرشده روی RabbitMQ باید دارای ساختار JSON استاندارد زیر باشند تا **ایزوله‌سازی `tenant_id`**، **Idempotency** و **ردیابی لاگ فعالیت‌ها (`correlation_id`)** تضمین شود:

| فیلد | نوع | اجباری | توضیح |
| :--- | :--- | :--- | :--- |
| `event_id` | `UUID (string)` | بله | شناسه یکتای رویداد (کلید اصلی برای بررسی Idempotency در Consumer) |
| `event_type` | `string` | بله | نام استاندارد رویداد (مطابق Routing Key) |
| `event_version` | `string` | بله | نسخه قرارداد رویداد (مثلاً `"1.0"`) |
| `tenant_id` | `UUID (string)` | بله | شناسه Tenant مالک رویداد برای ایزوله‌سازی کامل |
| `correlation_id` | `UUID (string)` | بله | شناسه همبستگی درخواست برای ردیابی سرتاسری در لاگ‌ها |
| `timestamp` | `ISO-8601 UTC` | بله | زمان تولید رویداد به فرمت UTC (مثال: `"2026-12-08T06:00:00Z"`) |
| `producer` | `string` | بله | نام میکروسرویس تولیدکننده |
| `payload` | `object` | بله | داده‌های اختصاصی رویداد (فاقد اطلاعات حساس مثل رمز عبور) |

---

## 2. ماتریس تولیدکننده و مصرف‌کننده (Producer / Consumer Matrix)

| نام رویداد (`event_type` / Routing Key) | Producer | Consumer(s) | هدف دامنه‌ای |
| :--- | :--- | :--- | :--- |
| `tenant.created` | `tenant-subscription-service` | `retention-engine-service`, `notification-service` | ایجاد تصویر اولیه Tenant و تنظیمات پایه در سرویس‌های پایین‌دستی |
| `subscription.activated` | `tenant-subscription-service` | `retention-engine-service`, `notification-service` | فعال‌سازی یا ارتقای اشتراک و به‌روزرسانی سهمیه/محدودیت‌های Tenant |
| `subscription.suspended` | `tenant-subscription-service` | `retention-engine-service`, `notification-service` | تعلیق یا انقضای اشتراک و توقف اجرای قوانین/ارسال پیام‌های جدید |
| `retention.reminder_due` | `retention-engine-service` | `notification-service` | درخواست ارسال پیام یادآوری/پیگیری برای مشتری در سررسید مشخص |
| `notification.dispatched` | `notification-service` | `retention-engine-service` | اطلاع‌رسانی موفقیت ارسال اعلان برای به‌روزرسانی وضعیت `RecallTask` |
| `notification.failed` | `notification-service` | `retention-engine-service` | اطلاع‌رسانی شکست نهایی ارسال اعلان برای ثبت خطا و اقدام جبرانی |

---

## 3. قرارداد تفصیلی رویدادها و نمونه JSON

### 3.1. `tenant.created`
- **Producer**: `tenant-subscription-service`
- **Consumers**: `retention-engine-service`, `notification-service`
- **توضیح**: پس از ثبت نام یک سازمان/کلینیک جدید در سیستم منتشر می‌شود.

```json
{
  "event_id": "8f1c3a2b-4d5e-4f6a-9b7c-1d2e3f4a5b6c",
  "event_type": "tenant.created",
  "event_version": "1.0",
  "tenant_id": "11111111-2222-4333-8444-555555555555",
  "correlation_id": "a9b8c7d6-e5f4-4321-8765-1234567890ab",
  "timestamp": "2026-12-08T06:00:00Z",
  "producer": "tenant-subscription-service",
  "payload": {
    "tenant_name": "کلینیک تخصصی آریا",
    "slug": "aria-clinic",
    "timezone": "Asia/Tehran",
    "locale": "fa-IR",
    "status": "active"
  }
}
```

### 3.2. `subscription.activated`
- **Producer**: `tenant-subscription-service`
- **Consumers**: `retention-engine-service`, `notification-service`
- **توضیح**: هنگام فعال‌سازی اشتراک اولیه، تمدید یا ارتقای پلن منتشر می‌شود تا محدودیت‌ها و سهمیه‌ها در سرویس‌های مصرف‌کننده همگام شوند.

```json
{
  "event_id": "2a4b6c8d-1e3f-4579-9abc-def012345678",
  "event_type": "subscription.activated",
  "event_version": "1.0",
  "tenant_id": "11111111-2222-4333-8444-555555555555",
  "correlation_id": "b1c2d3e4-f5a6-4789-8012-3456789abcdef",
  "timestamp": "2026-12-08T06:05:00Z",
  "producer": "tenant-subscription-service",
  "payload": {
    "subscription_id": "99999999-8888-4777-8666-555555555555",
    "plan_code": "pro_monthly",
    "plan_name": "پلن حرفه‌ای",
    "max_customers": 5000,
    "monthly_notification_quota": 10000,
    "starts_at": "2026-12-08T06:05:00Z",
    "expires_at": "2027-01-07T06:05:00Z"
  }
}
```

### 3.3. `subscription.suspended`
- **Producer**: `tenant-subscription-service`
- **Consumers**: `retention-engine-service`, `notification-service`
- **توضیح**: در صورت انقضای اشتراک یا تعلیق دستی توسط ادمین منتشر می‌شود.

```json
{
  "event_id": "3b5d7f9a-2c4e-4680-9123-abcdef456789",
  "event_type": "subscription.suspended",
  "event_version": "1.0",
  "tenant_id": "11111111-2222-4333-8444-555555555555",
  "correlation_id": "c2d3e4f5-a6b7-4890-9123-456789abcdef",
  "timestamp": "2026-12-08T06:10:00Z",
  "producer": "tenant-subscription-service",
  "payload": {
    "subscription_id": "99999999-8888-4777-8666-555555555555",
    "reason": "subscription_expired",
    "suspended_at": "2026-12-08T06:10:00Z"
  }
}
```

### 3.4. `retention.reminder_due`
- **Producer**: `retention-engine-service`
- **Consumer**: `notification-service`
- **توضیح**: وقتی موتور حفظ مشتری تشخیص دهد زمان یادآوری/پیگیری یک مشتری فرا رسیده، این رویداد را برای ارسال اعلان تولید می‌کند.

```json
{
  "event_id": "4c6e8a0b-3d5f-4791-a234-567890abcdef",
  "event_type": "retention.reminder_due",
  "event_version": "1.0",
  "tenant_id": "11111111-2222-4333-8444-555555555555",
  "correlation_id": "d3e4f5a6-b7c8-4901-a234-567890abcdef",
  "timestamp": "2026-12-08T06:15:00Z",
  "producer": "retention-engine-service",
  "payload": {
    "recall_task_id": "77777777-6666-4555-8444-333333333333",
    "customer_id": "66666666-5555-4444-8333-222222222222",
    "customer_name": "سارا محمدی",
    "recipient_phone": "+989121234567",
    "recipient_email": "sara@example.com",
    "channel": "sms",
    "template_code": "visit_followup_30d",
    "template_vars": {
      "customer_name": "سارا محمدی",
      "clinic_name": "کلینیک تخصصی آریا",
      "days_since_last_visit": 30
    }
  }
}
```

### 3.5. `notification.dispatched`
- **Producer**: `notification-service`
- **Consumer**: `retention-engine-service`
- **توضیح**: پس از ارسال موفق اعلان توسط سرویس نوتیفیکیشن، نتیجه جهت تکمیل وضعیت پیگیری به موتور Retention اعلام می‌شود.

```json
{
  "event_id": "5d7f9b1c-4e6a-4802-b345-678901abcdef",
  "event_type": "notification.dispatched",
  "event_version": "1.0",
  "tenant_id": "11111111-2222-4333-8444-555555555555",
  "correlation_id": "d3e4f5a6-b7c8-4901-a234-567890abcdef",
  "timestamp": "2026-12-08T06:15:04Z",
  "producer": "notification-service",
  "payload": {
    "notification_id": "88888888-7777-4666-8555-444444444444",
    "recall_task_id": "77777777-6666-4555-8444-333333333333",
    "channel": "sms",
    "provider": "mock_sms_gateway",
    "provider_message_id": "msg_987654321",
    "dispatched_at": "2026-12-08T06:15:03Z"
  }
}
```

### 3.6. `notification.failed`
- **Producer**: `notification-service`
- **Consumer**: `retention-engine-service`
- **توضیح**: در صورت شکست ارسال اعلان پس از اتمام تلاش‌های مجاز، جهت ثبت وضعیت ناموفق و امکان پیگیری دستی اپراتور منتشر می‌شود.

```json
{
  "event_id": "6e8a0c2d-5f7b-4913-c456-789012abcdef",
  "event_type": "notification.failed",
  "event_version": "1.0",
  "tenant_id": "11111111-2222-4333-8444-555555555555",
  "correlation_id": "d3e4f5a6-b7c8-4901-a234-567890abcdef",
  "timestamp": "2026-12-08T06:16:00Z",
  "producer": "notification-service",
  "payload": {
    "notification_id": "88888888-7777-4666-8555-444444444444",
    "recall_task_id": "77777777-6666-4555-8444-333333333333",
    "channel": "sms",
    "error_code": "PROVIDER_TIMEOUT",
    "error_message": "Upstream SMS provider did not respond within timeout.",
    "failed_at": "2026-12-08T06:16:00Z"
  }
}
```

---

## 4. قوانین پیاده‌سازی Queue، DLQ و Idempotency

1. **صف‌های مجزا برای هر Consumer**: هر سرویس صف اختصاصی خود را به Exchange `drflow.events` با Binding Keyهای مورد نیاز متصل می‌کند (مثال: `retention.events.queue` و `notification.events.queue`).
2. **Dead-Letter Exchange**: هر صف باید با `x-dead-letter-exchange: drflow.dlx` پیکربندی شود تا پیام‌های خراب (Poison Messages) پس از حداکثر Retry به صف‌های `.dlq` منتقل و لاگ شوند.
3. **ضمانت Idempotency**: Consumer موظف است قبل از هر تغییری در دیتابیس، وجود `event_id` را در جدول `processed_events` بررسی کند و تنها در صورتی که قبلاً پردازش نشده باشد، عملیات دامنه‌ای و ثبت `event_id` را به‌صورت اتمیک انجام دهد.
