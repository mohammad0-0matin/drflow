---
trigger: always_on
description: قوانین بنیادین معماری Microservices، ایزوله‌سازی Multi-Tenant، استقلال دیتابیس و ارتباط غیرهمزمان DrFlow
---

# DrFlow Architecture Rules

تمامی Agentها و توسعه‌دهندگان در مخزن **DrFlow** موظف به رعایت دقیق قوانین معماری زیر در تمام مراحل طراحی، کدنویسی، تست و مستندسازی هستند:

## 1. استقلال محصول (Standalone SaaS Product)
- **DrFlow** یک محصول **SaaS مستقل** (پلتفرم هوشمند حفظ و بازگشت مشتری / Patient & Customer Retention SaaS) است.
- در فاز فعلی، DrFlow **کاملاً مستقل از «سلامت یار»** طراحی و پیاده‌سازی می‌شود؛ هیچ وابستگی مستقیم کدی، API همزمان یا دسترسی دیتابیسی به پروژه «سلامت یار» مجاز نیست.

## 2. ایزوله‌سازی کامل Multi-Tenancy (`tenant_id`)
- هر مدل دامنه‌ای (Domain Model)، جدول دیتابیس، کوئری ORM، فایل لاگ، پیام رویداد و Endpoint در میکروسرویس‌ها **باید دارای `tenant_id` باشد و به‌صورت کامل بر اساس `tenant_id` ایزوله شود**.
- هیچ کوئری دامنه‌ای بدون فیلتر صریح `tenant_id` مجاز نیست (به‌جز جداول رجیستری سطح پلتفرم در `tenant-subscription-service` مانند جدول `Tenant` یا `SubscriptionPlan`).
- `tenant_id` باید از طریق **API Gateway** (از توکن احراز هویت / Claimهای تاییدشده) استخراج و در هدرهای داخلی امن (مانند `X-Tenant-ID`) به سرویس‌های پشتیبان منتقل شود؛ سرویس‌ها نباید به `tenant_id` دلخواه ارسالی مستقیم کلاینت بدون اعتبارسنجی Gateway اعتماد کنند.

## 3. استقلال دیتابیس هر میکروسرویس (Database-per-Service)
هر میکروسرویس مالک دیتابیس PostgreSQL اختصاصی خودش است و فقط به همان دیتابیس متصل می‌شود:

| میکروسرویس | مسیر مخزن | نام دیتابیس PostgreSQL | سرویس Docker |
| :--- | :--- | :--- | :--- |
| Tenant & Subscription Service | `services/tenant-subscription-service/` | `tenant_subscription_db` | `postgres-tenant` |
| Retention Engine Service | `services/retention-engine-service/` | `retention_engine_db` | `postgres-retention` |
| Notification Service | `services/notification-service/` | `notification_db` | `postgres-notification` |

- **قانون خط قرمز**: هیچ میکروسرویسی تحت هیچ شرایطی حق اتصال مستقیم به دیتابیس سرویس دیگر، اشتراک‌گذاری جدول، اجرای `JOIN` بین‌دیتابیسی یا تعریف `ForeignKey` به دیتابیس سرویس دیگر را ندارد.
- برای ارجاع‌های بین‌سرویسی فقط از شناسه‌های منطقی (مانند `tenant_id`، `user_id`، `customer_id`) و همگام‌سازی غیرهمزمان داده‌های مورد نیاز از طریق رویدادها استفاده می‌شود.

## 4. ارتباط غیرهمزمان (Event-Driven) و Idempotency
- ارتباط بین میکروسرویس‌ها **صرفاً به‌صورت غیرهمزمان (Asynchronous)** و از طریق **RabbitMQ Events** انجام می‌شود.
- فراخوانی مستقیم همزمان (Synchronous HTTP/REST/gRPC) بین میکروسرویس‌ها ممنوع است.
- **تمام رویدادها و Consumerها باید Idempotent باشند**:
  - هر پیام دارای یک `event_id` یکتا (UUID v4) است.
  - هر میکروسرویس مصرف‌کننده باید `event_id` رویدادهای پردازش‌شده را در جدول محلی خود (مثلاً `processed_events`) داخل همان تراکنش دیتابیس (`transaction.atomic()`) ثبت کند تا در صورت تحویل تکراری (At-least-once delivery)، رویداد مجدداً اعمال نشود.
- برای خطاهای پایدار در مصرف رویدادها، استفاده از **Retry** و انتقال به **Dead-Letter Queue (DLQ)** الزامی است.

## 5. API Gateway و مشاهده‌پذیری (Observability & Activity Logs)
- تمام ترافیک ورودی کلاینت‌ها (پنل ادمین/سازمان و پنل کاربری) صرفاً از طریق `gateway/` وارد سیستم می‌شود.
- **ثبت لاگ فعالیت‌ها (Activity & Audit Logging)** در تمام لایه‌ها الزامی است:
  - لاگ درخواست‌های ورودی در API Gateway با `correlation_id` و `tenant_id`
  - لاگ انتشار و مصرف رویدادهای RabbitMQ با `event_id` و `correlation_id`
  - لاگ عملیات حساس دامنه‌ای و ارسال اعلان‌ها در دیتابیس هر سرویس
