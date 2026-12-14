# DrFlow API Gateway

نقطه ورود واحد (Single Entry Point) برای تمام درخواست‌های پنل ادمین/سازمان، پنل کاربری و لینک‌های عمومی بیماران در پلتفرم **DrFlow**.

## چرا FastAPI + httpx + Uvicorn انتخاب شده است؟

1. **معماری غیرمسدودکننده (Async I/O Reverse Proxy)**: در API Gateway بخش عمده زمان صرف انتظار برای پاسخ میکروسرویس‌های پشتیبان می‌شود؛ استفاده از `FastAPI` و `httpx.AsyncClient` امکان مدیریت هم‌زمان درخواست‌ها با سربار بسیار کم و Connection Pooling را فراهم می‌کند.
2. **کنترل دقیق امنیت و Multi-Tenancy در لایه لبه**: اعتبارسنجی توکن `JWT`، استخراج `tenant_id` و جلوگیری از جعل هدر `X-Tenant-ID` قبل از رسیدن ترافیک به سرویس‌های پشتیبان انجام می‌شود.
3. **تولید و انتشار `X-Correlation-ID` و لاگ متمرکز فعالیت‌ها**: هر درخواست عبوری دارای `correlation_id` یکتا شده و در `GatewayActivityLogStore` (با قابلیت خروجی ساختاریافته JSONL و مشاهده از طریق `/api/gateway/activity-logs/`) ثبت می‌شود.
4. **مدیریت خطای استاندارد JSON**: در صورت در دسترس نبودن یا Timeout هر میکروسرویس، پاسخ JSON استاندارد (`502` / `504`) همراه با `correlation_id` بازگردانده می‌شود.

## جدول مسیریابی (Routing Table)

| مسیر ورودی Gateway | سرویس مقصد | نیاز به `X-Tenant-ID` |
| :--- | :--- | :--- |
| `/health/`, `/api/health/` | `api-gateway` | خیر |
| `/api/gateway/services-health/` | وضعیت تجمیعی هر ۳ سرویس | خیر |
| `/api/gateway/activity-logs/` | لاگ فعالیت‌های عبوری Gateway | خیر (فیلتر اختیاری) |
| `/api/tenants/**`, `/api/plans/**` | `tenant-subscription-service` | خیر |
| `/api/users/**`, `/api/subscriptions/**`, `/api/tenant-service/**` | `tenant-subscription-service` | **بله** |
| `/api/public/followups/**` | `retention-engine-service` | خیر |
| `/api/patients/**`, `/api/retention-rules/**`, `/api/schedules/**`, `/api/visits/**`, `/api/analytics/**`, `/api/retention-service/**` | `retention-engine-service` | **بله** |
| `/api/public/unsubscribe/**` | `notification-service` | خیر |
| `/api/dispatches/**`, `/api/preferences/**`, `/api/notification-service/**` | `notification-service` | **بله** |
| `/api/activity-logs/**` | بر اساس `?service=tenant\|retention\|notification` | **بله** |

## اجرای تست‌ها و سرویس

```bash
# اجرای تست‌های Gateway
.venv/bin/pytest -v

# اجرای محلی سرور Gateway
.venv/bin/uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```
