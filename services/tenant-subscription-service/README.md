# Tenant & Subscription Service

میکروسرویس مدیریت سازمان‌ها (Tenants)، کاربران هر سازمان، پلن‌های اشتراک، چرخه حیات اشتراک، سهمیه‌ها و لاگ فعالیت‌ها در پلتفرم **DrFlow**.

- **Database**: `tenant_subscription_db` (`postgres-tenant:5433`)
- **Port**: `8001`
- **Produces**: `tenant.created`, `subscription.activated`, `subscription.suspended`
- **Consumes**: `notification.dispatched`, `notification.failed` (به‌صورت Idempotent از طریق `ProcessedEvent`)

## Endpoints

- `GET /api/health/` و `GET /health/` — بررسی سلامت سرویس و اتصال دیتابیس
- `CRUD /api/tenants/` — مدیریت سازمان‌ها (انتشار `tenant.created` هنگام ساخت)
- `CRUD /api/plans/` — کاتالوگ پلن‌های اشتراک
- `CRUD /api/users/` — کاربران مستأجر (الزامی بودن `X-Tenant-ID` و بررسی سقف `max_users`)
- `CRUD /api/subscriptions/` — اشتراک‌های مستأجر (الزامی بودن `X-Tenant-ID`)
  - `GET /api/subscriptions/current/` — اشتراک فعال/آزمایشی فعلی مستأجر
  - `POST /api/subscriptions/{id}/activate/` — فعال‌سازی اشتراک و انتشار `subscription.activated`
  - `POST /api/subscriptions/{id}/suspend/` — تعلیق اشتراک و انتشار `subscription.suspended`
- `GET /api/activity-logs/` — گزارش فعالیت‌های مستأجر (فیلترپذیر با `action` و `actor_type`)

## اجرای تست‌ها و Worker مصرف رویداد

```bash
# اجرای تست‌ها در محیط لوکال (بدون نیاز به PostgreSQL در حال اجرا)
TENANT_DB_ENGINE=django.db.backends.sqlite3 .venv/bin/python manage.py test -v 2

# اجرای مصرف‌کننده رویدادهای RabbitMQ
.venv/bin/python manage.py run_event_consumer
```
