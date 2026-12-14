# معیار ۱: رابط کاربری فارسی RTL، ایزوله‌سازی Multi-Tenant و اشتراک واقعی

این سند نحوه پوشش **معیار ۱ ارزیابی پایان ترم** را در پلتفرم SaaS مستقل **DrFlow** تشریح می‌کند.

---

## ۱. هویت مستقل محصول و استانداردهای UI/UX فارسی RTL

**DrFlow** یک پلتفرم SaaS مستقل برای **حفظ و بازگشت مراجعین کلینیک‌ها و مراکز درمانی** است (بدون هیچ وابستگی کدی یا دیتابیسی به «سلامت یار»).

ویژگی‌های پیاده‌سازی‌شده در [frontend/](file:///home/matin/Projects/drflow/frontend/README.md):
- **راست‌به‌چپ کامل (`dir="rtl"`, `lang="fa"`)**: تنظیم‌شده در [index.html](file:///home/matin/Projects/drflow/frontend/index.html) و [AppShell.tsx](file:///home/matin/Projects/drflow/frontend/src/components/layout/AppShell.tsx).
- **فونت استاندارد فارسی `Vazirmatn`**: بارگذاری‌شده در `index.html` و تعریف‌شده به‌عنوان فونت اصلی در [tailwind.config.js](file:///home/matin/Projects/drflow/frontend/tailwind.config.js) و [index.css](file:///home/matin/Projects/drflow/frontend/src/index.css).
- **تم معنایی Shadcn/Tailwind و Dark Mode**: تمام رنگ‌ها از متغیرهای CSS معنایی (`--background`, `--foreground`, `--card`, `--primary`, `--secondary`, `--muted`, `--accent`, `--destructive`, `--success`, `--warning`, `--border`, `--input`, `--ring`) استفاده می‌کنند و از رنگ‌های هاردکدشده Tailwind پرهیز شده است. تغییر تم در [ThemeContext.tsx](file:///home/matin/Projects/drflow/frontend/src/context/ThemeContext.tsx) مدیریت می‌شود.
- **حالت دموی تعاملی (Offline Fallback)**: در صورت در دسترس نبودن موقت `API Gateway` در زمان دمو، کلاینت [api.ts](file:///home/matin/Projects/drflow/frontend/src/lib/api.ts) خطای شبکه را مدیریت کرده و [TenantContext.tsx](file:///home/matin/Projects/drflow/frontend/src/context/TenantContext.tsx) داده‌های چندمستأجری فارسی را از [demoData.ts](file:///home/matin/Projects/drflow/frontend/src/lib/demoData.ts) بارگذاری می‌کند.

---

## ۲. ساختار دو بخشی رابط کاربری (ادمین/سازمان و کاربری)

رابط کاربری در [App.tsx](file:///home/matin/Projects/drflow/frontend/src/App.tsx) و [AppShell.tsx](file:///home/matin/Projects/drflow/frontend/src/components/layout/AppShell.tsx) به دو فضای کاری مجزا تقسیم شده است:

| فضا | صفحات پیاده‌سازی‌شده | قابلیت‌های کلیدی |
| :--- | :--- | :--- |
| **بخش ادمین و مدیریت سازمان (`Tenant & Admin Workspace`)** | [OverviewPage.tsx](file:///home/matin/Projects/drflow/frontend/src/pages/admin/OverviewPage.tsx)، [TenantsAndPlansPage.tsx](file:///home/matin/Projects/drflow/frontend/src/pages/admin/TenantsAndPlansPage.tsx)، [RetentionPage.tsx](file:///home/matin/Projects/drflow/frontend/src/pages/admin/RetentionPage.tsx)، [NotificationsPage.tsx](file:///home/matin/Projects/drflow/frontend/src/pages/admin/NotificationsPage.tsx)، [ActivityLogsPage.tsx](file:///home/matin/Projects/drflow/frontend/src/pages/admin/ActivityLogsPage.tsx) | تغییر سازمان فعال (`X-Tenant-ID`)، ساخت سازمان و کاربر، مدیریت پلن و فعال‌سازی/تعلیق اشتراک، ثبت بیمار و قانون بازگشت، ثبت مراجعه با تولید `token_code`، پردازش سررسیدها، مدیریت ارسال و تلاش مجدد پیام، مشاهده لاگ فعالیت‌ها و داشبورد ROI |
| **بخش کاربری و مراجعین (`User / Patient Experience`)** | [FollowUpPortalPage.tsx](file:///home/matin/Projects/drflow/frontend/src/pages/user/FollowUpPortalPage.tsx)، [UnsubscribePage.tsx](file:///home/matin/Projects/drflow/frontend/src/pages/user/UnsubscribePage.tsx) | دسترسی عمومی بدون لاگین ادمین؛ جستجو و تایید یادآور با `token_code` (مسیر مستقیم `/followup/:tokenCode` یا ورود دستی) جهت ثبت `ReturnConversion`؛ و صفحه عمومی مدیریت ترجیحات و لغو اشتراک پیام (`/unsubscribe`) |

---

## ۳. پیاده‌سازی واقعی Multi-Tenancy (`tenant_id` و `X-Tenant-ID`)

ایزوله‌سازی مستأجرها از لایه رابط کاربری تا دیتابیس هر سرویس به‌صورت سرتاسری اعمال شده است:

```mermaid
flowchart LR
    UI["رابط کاربری React\nارسال X-Tenant-ID و X-Correlation-ID"] --> GW["API Gateway\nبررسی JWT / X-Tenant-ID در auth.py"]
    GW -->|"تزریق هدرهای تاییدشده"| MW["TenantContextMiddleware\nتنظیم ContextVar در هر سرویس"]
    MW --> PERM["RequireValidTenant\nرد درخواست فاقد یا نامعتبر X-Tenant-ID"]
    PERM --> ORM["TenantScopedManager & Model\nفیلتر خودکار کوئری‌ها با tenant_id"]
```

- **در API Gateway**: ماژول [auth.py](file:///home/matin/Projects/drflow/gateway/app/auth.py) در صورت وجود توکن JWT، ادعای `tenant_id` را استخراج کرده و در صورت مغایرت با هدر `X-Tenant-ID` درخواست را با `403` رد می‌کند؛ در مسیرهای مستأجر-محور بدون `X-Tenant-ID` معتبر نیز با کد `400` یا `403` جلوگیری می‌شود.
- **در هر ۳ میکروسرویس Django**: کلاس پایه انتزاعی `TenantScopedModel` و `TenantScopedManager` (با کمک `ContextVar` در `apps/core/context.py` و `apps/core/models.py`) تضمین می‌کنند تمام رکوردها دارای `tenant_id` ایندکس‌شده باشند و هیچ مستأجری نتواند به داده‌های مستأجر دیگر دسترسی داشته باشد (تاییدشده با تست‌های Cross-Tenant Isolation در هر ۳ سرویس).

---

## ۴. چرخه حیات اشتراک واقعی و تاثیر آن بر رفتار سیستم

وضعیت اشتراک در `tenant-subscription-service` مدیریت شده و از طریق رویدادهای RabbitMQ (`subscription.activated` و `subscription.suspended`) در `TenantSnapshot` سرویس‌های پایین‌دستی همگام‌سازی می‌شود:

```mermaid
stateDiagram-v2
    [*] --> trial : "ثبت سازمان و دوره آزمایشی"
    trial --> active : "POST /api/subscriptions/{id}/activate/"
    active --> suspended : "POST /api/subscriptions/{id}/suspend/"
    suspended --> active : "فعال‌سازی مجدد (subscription.activated)"
    active --> expired : "پایان مهلت اشتراک"
```

### اثر واقعی تغییر وضعیت اشتراک و سهمیه در سرویس‌ها:
1. **`tenant-subscription-service`**: هنگام افزودن کاربر جدید (`POST /api/users/`), سقف `max_users` پلن فعال بررسی می‌شود؛ با دریافت رویداد `notification.dispatched` فیلد `used_quota` افزایش می‌یابد.
2. **`retention-engine-service`**: با مصرف `subscription.suspended` تمام زمان‌بندی‌های `pending` و `queued` آن مستأجر به وضعیت `paused` منتقل می‌شوند و endpointهای `POST /api/visits/` و `POST /api/schedules/process-due/` تا زمان فعال‌سازی مجدد خطای `403 Forbidden` برمی‌گردانند. با مصرف `subscription.activated` زمان‌بندی‌های `paused` به `pending` بازگردانده می‌شوند.
3. **`notification-service`**: با مصرف `subscription.suspended` پیام‌های در صف `queued` به `blocked` تغییر یافته و ارسال پیام جدید تا زمان فعال‌سازی مجدد یا در صورت اتمام سهمیه (`used_monthly_quota >= monthly_notification_quota`) مسدود (`blocked`) ثبت و در `DeliveryLog` گزارش می‌شود.
