# مستندات فنی و معماری DrFlow

این پوشه مستندات کامل پروژه **DrFlow** (پلتفرم SaaS مستقل حفظ و بازگشت مراجعین کلینیک‌ها) را شامل می‌شود و تمام ۵ معیار ارزیابی پایان ترم را منطبق با کدهای پیاده‌سازی‌شده پوشش می‌دهد:

| فایل | معیارهای پوشش‌داده‌شده | محتوای کلیدی |
| :--- | :--- | :--- |
| [01-ui-multi-tenancy-and-subscriptions.md](file:///home/matin/Projects/drflow/docs/01-ui-multi-tenancy-and-subscriptions.md) | **معیار ۱** | رابط کاربری فارسی RTL، دو بخش ادمین/سازمان و کاربری، پیاده‌سازی `X-Tenant-ID` و چرخه حیات واقعی اشتراک |
| [02-microservices-and-erd.md](file:///home/matin/Projects/drflow/docs/02-microservices-and-erd.md) | **معیارهای ۲ و ۳** | معرفی و مرز مسئولیت هر ۳ میکروسرویس + API Gateway و **۳ دیاگرام ERD مستقل** (`tenant_subscription_db`, `retention_engine_db`, `notification_db`) |
| [03-events-gateway-and-activity-logs.md](file:///home/matin/Projects/drflow/docs/03-events-gateway-and-activity-logs.md) | **معیارهای ۴ و ۵** | دیاگرام Eventهای RabbitMQ (`drflow.events` / `drflow.dlx`)، Idempotency با `ProcessedEvent`، فناوری `api-gateway` و لاگ فعالیت‌ها |
| [04-activity-flow-and-runbook.md](file:///home/matin/Projects/drflow/docs/04-activity-flow-and-runbook.md) | **جریان کار و اجرا** | دیاگرام‌های Sequence برای چرخه بازگشت/ROI و تعلیق/لغو اشتراک + راهنمای اجرای Docker Compose و تست‌ها |

## مرجع قوانین و قراردادهای مخزن
- [drflow-architecture.md](file:///home/matin/Projects/drflow/.agents/rules/drflow-architecture.md)
- [domain-and-grading.md](file:///home/matin/Projects/drflow/.agents/rules/domain-and-grading.md)
- [event-contracts.md](file:///home/matin/Projects/drflow/.agents/rules/event-contracts.md)
- [frontend-rtl-saas.md](file:///home/matin/Projects/drflow/.agents/rules/frontend-rtl-saas.md)
