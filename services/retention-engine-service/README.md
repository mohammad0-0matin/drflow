# Retention Engine Service

میکروسرویس موتور حفظ و بازگشت بیماران/مشتریان در پلتفرم **DrFlow**؛ مسئول مدیریت پرونده مراجعان، قوانین بازگشت (`RetentionRule`)، زمان‌بندی یادآوری (`FollowUpSchedule` با `token_code` اختصاصی)، ثبت بازگشت موفق (`ReturnConversion`) و محاسبه نرخ بازگشت و ROI.

- **Database**: `retention_engine_db` (`postgres-retention:5434`)
- **Port**: `8002`
- **Produces**: `retention.reminder_due`, `retention.conversion_recorded`
- **Consumes**: `tenant.created`, `subscription.activated`, `subscription.suspended`, `notification.dispatched`, `notification.failed`, `patient.opted_out`, `notification.unsubscribed` (به‌صورت Idempotent از طریق `ProcessedEvent`)

## Endpoints

- `GET /api/health/` و `GET /health/` — بررسی سلامت سرویس و اتصال دیتابیس
- `CRUD /api/patients/` و `POST /api/patients/{id}/opt-out/` — مدیریت بیماران در محدوده `X-Tenant-ID`
- `CRUD /api/retention-rules/` — مدیریت قوانین بازگشت بیمار (`checkup`، `beauty`، `post_visit` و ...)
- `CRUD /api/schedules/` — مدیریت زمان‌بندی‌های پیگیری
  - `POST /api/schedules/register-visit/` و `POST /api/visits/` — ثبت مراجعه و تولید زمان‌بندی با `token_code` یکتا
  - `POST /api/schedules/process-due/` — انتقال سررسیدهای `pending` به `queued` و انتشار `retention.reminder_due`
- `GET /api/public/followups/<token_code>/` — مشاهده جزئیات یادآور بدون نیاز به لاگین
- `POST /api/public/followups/<token_code>/confirm/` — ثبت بازگشت بیمار و ایجاد `ReturnConversion` + انتشار `retention.conversion_recorded`
- `GET /api/analytics/roi/` — گزارش نرخ بازگشت و بازگشت سرمایه (ROI) در محدوده `tenant_id`
- `GET /api/activity-logs/` — مشاهده لاگ فعالیت‌های موتور بازگشت

## اجرای تست‌ها و دستورات مدیریتی

```bash
# اجرای تست‌ها در محیط لوکال
RETENTION_DB_ENGINE=django.db.backends.sqlite3 .venv/bin/python manage.py test -v 2

# پردازش سررسیدها از خط فرمان
.venv/bin/python manage.py process_due_schedules

# اجرای مصرف‌کننده رویدادهای RabbitMQ
.venv/bin/python manage.py run_event_consumer
```
