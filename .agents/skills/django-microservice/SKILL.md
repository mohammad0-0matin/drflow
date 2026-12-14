---
name: django-microservice
description: >-
  راهنمای استاندارد ساخت، پیکربندی و توسعه میکروسرویس‌های Django + DRF در پروژه DrFlow
  شامل ایزوله‌سازی Multi-Tenant، اتصال به PostgreSQL اختصاصی، انتشار/مصرف رویدادهای RabbitMQ
  به‌صورت Idempotent و ثبت لاگ فعالیت‌ها. هنگام ایجاد یا توسعه هر سرویس در مسیر services/ استفاده شود.
---

# Django Microservice Blueprint for DrFlow

این مهارت الگوی استاندارد طراحی و پیاده‌سازی هر میکروسرویس Django را در پروژه **DrFlow** مشخص می‌کند. پیش از تغییر یا ایجاد کد در `services/*`، قوانین موجود در `.agents/rules/` را نیز مد نظر قرار دهید.

## 1. ساختار استاندارد پوشه‌ها در هر میکروسرویس

هر سرویس در مسیر `services/<service-name>/` باید از ساختار ماژولار زیر پیروی کند:

```text
services/<service-name>/
├── config/                  # تنظیمات Django (settings.py, urls.py, wsgi.py)
├── apps/
│   ├── core/                # TenantModel, TenantMiddleware, CorrelationID, ActivityLog
│   ├── events/              # RabbitMQ Publisher, Consumer, ProcessedEvent (Idempotency)
│   └── <domain_app>/        # مدل‌ها، Serializerها، ViewSetها و سرویس‌های دامنه
├── manage.py
├── requirements.txt
├── Dockerfile
└── README.md
```

## 2. الزامات Multi-Tenancy (`tenant_id`)

1. **مدل پایه دامنه‌ای (`TenantScopedModel`)**:
   - تمام مدل‌های دامنه‌ای باید از یک کلاس پایه `abstract = True` دارای فیلد `tenant_id = models.UUIDField(db_index=True)` و زمان‌های `created_at` / `updated_at` ارث‌بری کنند.
2. **اجبار فیلتر `tenant_id`**:
   - دسترسی به رکوردها باید از طریق Manager/QuerySet ایزوله (یا فیلتر صریح `.filter(tenant_id=request.tenant_id)`) انجام شود.
   - برای آبجکت‌های تکی (`get_object_or_404` / `retrieve` / `update` / `delete`) همیشه `tenant_id` را در شرط کوئری لحاظ کنید تا امکان IDOR بین Tenantها صفر باشد.
3. **استخراج Context از API Gateway**:
   - یک Middleware در `apps/core/` تعریف کنید که هدرهای `X-Tenant-ID` و `X-Correlation-ID` ارسال‌شده از `gateway/` را اعتبارسنجی (UUID معتبر) و روی `request` قرار دهد.
   - هر درخواست به Endpointهای دامنه‌ای بدون `X-Tenant-ID` معتبر (به‌جز Healthcheck و Endpointهای رجیستری/ثبت‌نام اولیه در `tenant-subscription-service`) باید با کد `400` یا `403` رد شود.

## 3. اتصال به دیتابیس اختصاصی PostgreSQL

- تنظیمات `DATABASES["default"]` باید فقط از متغیرهای محیطی همان سرویس خوانده شود (`DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_HOST`, `DB_PORT`).
- نام دیتابیس و پورت هر سرویس:
  - `tenant-subscription-service` -> `tenant_subscription_db` (پورت پیش‌فرض `5433`)
  - `retention-engine-service` -> `retention_engine_db` (پورت پیش‌فرض `5434`)
  - `notification-service` -> `notification_db` (پورت پیش‌فرض `5435`)
- هیچ میکروسرویسی اجازه تعریف اتصال دیتابیس دوم به دیتابیس سرویس دیگر را ندارد.

## 4. الگوی RabbitMQ Publisher و Consumer (با Idempotency)

### الف) انتشار رویداد (Publisher)
- Exchange هدف: `drflow.events` از نوع `topic` و `durable=True`.
- تمام پیام‌ها باید مطابق Envelope استاندارد در `.agents/rules/event-contracts.md` ساخته شوند (`event_id`, `event_type`, `event_version`, `tenant_id`, `correlation_id`, `timestamp`, `producer`, `payload`).
- در صورت امکان، ثبت تغییر دیتابیس و آماده‌سازی پیام با الگوی Outbox یا بلافاصله پس از `transaction.on_commit(...)` انجام شود تا پیام برای تراکنش Rollbackشده منتشر نشود.

### ب) مصرف رویداد (Consumer & Idempotency)
- هر سرویس یک Management Command برای اجرای Worker مصرف‌کننده دارد (مثلاً `python manage.py run_event_consumer`).
- الگوریتم پردازش هر پیام:
  1. پارس JSON و اعتبارسنجی فیلدهای اجباری (`event_id`, `event_type`, `tenant_id`).
  2. شروع تراکنش اتمیک دیتابیس (`with transaction.atomic():`).
  3. بررسی جدول محلی `ProcessedEvent` با کلید یکتا `event_id`:
     - اگر `event_id` قبلاً ثبت شده بود، پیام را **Ack** کنید و از پردازش مجدد صرف‌نظر کنید.
     - در غیر این صورت، منطق دامنه‌ای را با ایزوله‌سازی `tenant_id` اجرا کنید، `ProcessedEvent` را ایجاد کنید و لاگ فعالیت را ثبت نمایید.
  4. در صورت موفقیت، پیام را `basic_ack` کنید؛ در صورت خطای موقت/پایدار مطابق سیاست Retry به DLQ (`drflow.dlx`) هدایت و لاگ کنید.

## 5. ثبت لاگ فعالیت‌ها (Activity Logging)

- هر عملیات دامنه‌ای مهم و هر انتشار/مصرف رویداد باید یک رکورد قابل ممیزی (Audit/Activity Log) شامل `tenant_id`, `correlation_id`, `actor_id` (در صورت وجود), `action` و `event_id` ثبت کند.
- لاگ‌های ساختاریافته کنسول (JSON یا فرمت استاندارد شامل `service`, `tenant_id`, `correlation_id`) نیز باید فعال باشند.

## 6. چک‌لیست تایید (Verification)

پس از توسعه یا تغییر هر میکروسرویس، دستورات زیر را داخل محیط سرویس اجرا و تایید کنید:
1. `python manage.py check`
2. `python manage.py makemigrations --check --dry-run`
3. اجرای تست‌های ایزوله‌سازی `tenant_id` و Idempotency مصرف رویداد:
   `python manage.py test` (یا `pytest`)
