# DrFlow — پلتفرم SaaS هوشمند حفظ و بازگشت مراجعین کلینیک‌ها

**DrFlow** یک محصول SaaS مستقل مبتنی بر معماری **Microservices** و **Event-Driven (RabbitMQ)** با ایزوله‌سازی کامل **Multi-Tenant (`tenant_id`)**، دیتابیس اختصاصی PostgreSQL برای هر سرویس، **API Gateway** یکپارچه و رابط کاربری **فارسی RTL** دو بخشی (پنل ادمین/سازمان و پورتال کاربری) است.

## اجزای سامانه

- **رابط کاربری (`frontend/`)**: React + TypeScript + Tailwind CSS (فارسی RTL با فونت Vazirmatn، تم معنایی روشن/تاریک و حالت دموی آفلاین) — [frontend/README.md](file:///home/matin/Projects/drflow/frontend/README.md)
- **درگاه واحد (`gateway/`)**: FastAPI + Uvicorn + httpx + PyJWT — [gateway/README.md](file:///home/matin/Projects/drflow/gateway/README.md)
- **سرویس مستأجر و اشتراک (`services/tenant-subscription-service/`)**: Django + DRF + `tenant_subscription_db` — [README](file:///home/matin/Projects/drflow/services/tenant-subscription-service/README.md)
- **سرویس موتور بازگشت و ROI (`services/retention-engine-service/`)**: Django + DRF + `retention_engine_db` — [README](file:///home/matin/Projects/drflow/services/retention-engine-service/README.md)
- **سرویس اعلان چندکاناله (`services/notification-service/`)**: Django + DRF + `notification_db` — [README](file:///home/matin/Projects/drflow/services/notification-service/README.md)
- **موتور رویداد و کانتینرها**: RabbitMQ (`drflow.events` / `drflow.dlx`) و ۳ پایگاه داده مستقل PostgreSQL در [docker-compose.yml](file:///home/matin/Projects/drflow/docker-compose.yml)

## مستندات معماری و ارزیابی (`docs/`)

برای مطالعه مستندات کامل ۵ معیار ارزیابی پایان ترم، از فهرست [docs/README.md](file:///home/matin/Projects/drflow/docs/README.md) استفاده کنید:
1. [رابط کاربری فارسی RTL، Multi-Tenancy و اشتراک واقعی (معیار ۱)](file:///home/matin/Projects/drflow/docs/01-ui-multi-tenancy-and-subscriptions.md)
2. [مرز مسئولیت میکروسرویس‌ها و ERDهای مستقل (معیارهای ۲ و ۳)](file:///home/matin/Projects/drflow/docs/02-microservices-and-erd.md)
3. [دیاگرام Eventهای RabbitMQ، API Gateway و لاگ فعالیت‌ها (معیارهای ۴ و ۵)](file:///home/matin/Projects/drflow/docs/03-events-gateway-and-activity-logs.md)
4. [دیاگرام‌های Sequence جریان کار و راهنمای اجرا (Runbook)](file:///home/matin/Projects/drflow/docs/04-activity-flow-and-runbook.md)

## راه‌اندازی سریع

```bash
cp .env.example .env
docker compose up --build -d
```
