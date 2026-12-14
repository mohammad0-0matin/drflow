# Notification Service

میکروسرویس ارسال چندکاناله اعلان‌ها (SMS / Email / Push / In-App)، مدیریت ترجیحات و لغو اشتراک مخاطبان (`NotificationPreference`)، ثبت ارسال‌ها (`MessageDispatch`) و لاگ جزئیات تحویل (`DeliveryLog`) در پلتفرم **DrFlow**.

- **Database**: `notification_db` (`postgres-notification:5435`)
- **Port**: `8003`
- **Consumes**: `tenant.created`, `subscription.activated`, `subscription.suspended`, `retention.reminder_due` (به‌صورت Idempotent از طریق `ProcessedEvent`)
- **Produces**: `notification.dispatched`, `notification.failed`, `notification.unsubscribed`

## Endpoints

- `GET /api/health/` و `GET /health/` — بررسی سلامت سرویس و اتصال دیتابیس
- `GET /api/dispatches/` و `GET /api/dispatches/{id}/` — مشاهده ارسال‌ها و `delivery_logs` در محدوده `X-Tenant-ID`
  - `POST /api/dispatches/{id}/retry/` — تلاش مجدد ارسال
  - `POST /api/dispatches/{id}/mark-delivered/` — ثبت تحویل نهایی (`delivered`)
- `CRUD /api/preferences/` — مدیریت ترجیحات ارتباطی و لغو اشتراک مخاطب در محدوده `X-Tenant-ID`
- `GET /api/activity-logs/` — مشاهده لاگ فعالیت‌های سرویس اعلان
- `GET /api/public/unsubscribe/<token>/` و `POST /api/public/unsubscribe/<token>/` و `POST /api/public/unsubscribe/` — لغو اشتراک عمومی مخاطب و انتشار رویداد `notification.unsubscribed`

## اجرای تست‌ها و Worker مصرف رویداد

```bash
# اجرای تست‌ها در محیط لوکال
NOTIFICATION_DB_ENGINE=django.db.backends.sqlite3 .venv/bin/python manage.py test -v 2

# اجرای مصرف‌کننده رویدادهای RabbitMQ
.venv/bin/python manage.py run_event_consumer
```
