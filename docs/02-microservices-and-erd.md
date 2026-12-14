# معیارهای ۲ و ۳: معماری میکروسرویس‌ها، مرز مسئولیت و ERD مستقل

این سند مرز مسئولیت سرویس‌های **DrFlow** (معیار ۲) و طراحی دیتابیس مستقل هر میکروسرویس بدون هیچ کلید خارجی بین‌دیتابیسی (معیار ۳) را مستند می‌کند.

---

## ۱. نمای کلی معماری (Microservices Architecture)

```mermaid
flowchart TB
    FE["Frontend (React + RTL Tailwind)\nPort 3000"] -->|"HTTP + X-Tenant-ID + X-Correlation-ID"| GW["API Gateway (FastAPI)\nPort 8000"]

    GW -->|"/api/tenants, /api/plans, /api/users, /api/subscriptions"| TS["tenant-subscription-service\nPort 8001"]
    GW -->|"/api/patients, /api/retention-rules, /api/schedules, /api/visits, /api/analytics/roi"| RE["retention-engine-service\nPort 8002"]
    GW -->|"/api/dispatches, /api/preferences, /api/public/unsubscribe"| NS["notification-service\nPort 8003"]

    TS <-->|"PostgreSQL Port 5433"| DB1[("tenant_subscription_db")]
    RE <-->|"PostgreSQL Port 5434"| DB2[("retention_engine_db")]
    NS <-->|"PostgreSQL Port 5435"| DB3[("notification_db")]

    TS <-->|"Async Topic Events"| RMQ(("RabbitMQ\ndrflow.events / drflow.dlx"))
    RE <-->|"Async Topic Events"| RMQ
    NS <-->|"Async Topic Events"| RMQ
```

---

## ۲. معرفی و مرز مسئولیت سرویس‌ها (Service Boundaries)

| سرویس | مسیر کد | دیتابیس اختصاصی | مسئولیت اصلی | مرز ممنوعه |
| :--- | :--- | :--- | :--- | :--- |
| **API Gateway** | [gateway/](file:///home/matin/Projects/drflow/gateway/README.md) | — (لاگ JSONL / حافظه) | نقطه ورود واحد، اعتبارسنجی JWT و `X-Tenant-ID`، تزریق `X-Correlation-ID`، مسیریابی، پایش سلامت تجمیعی و ثبت لاگ فعالیت‌های عبوری | منطق دامنه کسب‌وکار یا دسترسی مستقیم به دیتابیس سرویس‌ها |
| **Tenant & Subscription Service** | [services/tenant-subscription-service/](file:///home/matin/Projects/drflow/services/tenant-subscription-service/README.md) | `tenant_subscription_db` (`postgres-tenant:5433`) | مدیریت سازمان‌ها (`Tenant`)، کاربران و نقش‌ها (`TenantUser`)، کاتالوگ پلن‌ها (`SubscriptionPlan`)، چرخه حیات اشتراک (`Subscription`) و محاسبه سهمیه | منطق قوانین بازگشت، زمان‌بندی بیمار یا ارسال پیامک/ایمیل |
| **Retention Engine Service** | [services/retention-engine-service/](file:///home/matin/Projects/drflow/services/retention-engine-service/README.md) | `retention_engine_db` (`postgres-retention:5434`) | مدیریت پرونده مراجعان (`Patient`)، قوانین بازگشت (`RetentionRule`)، زمان‌بندی یادآوری (`FollowUpSchedule` با `token_code`)، ثبت بازگشت (`ReturnConversion`) و محاسبه ROI | اتصال مستقیم به درگاه پیامک/ایمیل یا نگهداری جدول کاربران و پلن‌های پرداخت |
| **Notification Service** | [services/notification-service/](file:///home/matin/Projects/drflow/services/notification-service/README.md) | `notification_db` (`postgres-notification:5435`) | رندر پیام، مدیریت ترجیحات و لغو اشتراک (`NotificationPreference`)، اعمال محدودیت اشتراک/سهمیه، ارسال چندکاناله (`MessageDispatch`) و نگهداری لاگ تحویل (`DeliveryLog`) | تصمیم‌گیری درباره زمان یا چرایی پیگیری بیمار |

---

## ۳. دیاگرام‌های ERD مستقل هر میکروسرویس (Database-per-Service)

طبق قانون معماری، **هیچ `ForeignKey` یا اتصال بین‌دیتابیسی وجود ندارد**؛ ارجاعات بین سرویس‌ها صرفاً از طریق شناسه‌های منطقی (`tenant_id`, `recall_task_id`, `customer_id`) و همگام‌سازی غیرهمزمان Eventها انجام می‌شود.

### ۳.۱. ERD دیتابیس `tenant_subscription_db`

```mermaid
erDiagram
    tenants {
        uuid id PK
        string name
        string slug UK
        string timezone
        string locale
        boolean is_active
        datetime created_at
        datetime updated_at
    }

    tenant_users {
        uuid id PK
        uuid tenant_id "Logical ref to Tenant"
        string full_name
        string phone
        string email
        string role
        boolean is_active
        datetime created_at
        datetime updated_at
    }

    subscription_plans {
        uuid id PK
        string name
        string code UK
        decimal monthly_price
        int message_quota
        int max_users
        int max_customers
        json features_json
        boolean is_active
        datetime created_at
        datetime updated_at
    }

    subscriptions {
        uuid id PK
        uuid tenant_id "Logical ref to Tenant"
        uuid plan_id FK
        string status
        datetime starts_at
        datetime ends_at
        int used_quota
        datetime created_at
        datetime updated_at
    }

    activity_logs {
        uuid id PK
        uuid tenant_id
        string actor_type
        string actor_id
        string action
        text description
        uuid correlation_id
        uuid event_id
        json metadata_json
        datetime created_at
        datetime updated_at
    }

    processed_events {
        uuid event_id PK
        string event_name
        uuid tenant_id
        uuid correlation_id
        datetime processed_at
    }

    subscription_plans ||--o{ subscriptions : "has"
```

### ۳.۲. ERD دیتابیس `retention_engine_db`

```mermaid
erDiagram
    tenant_snapshots {
        uuid tenant_id PK
        string tenant_name
        string slug
        boolean is_active
        string subscription_status
        string plan_code
        int max_customers
        int monthly_notification_quota
        datetime synced_at
    }

    patients {
        uuid id PK
        uuid tenant_id
        string full_name
        string phone
        string email
        boolean opted_out
        string external_ref
        datetime created_at
        datetime updated_at
    }

    retention_rules {
        uuid id PK
        uuid tenant_id
        string title
        string category
        int trigger_after_days
        string discount_code_prefix
        string channel
        string template_code
        decimal estimated_cost
        boolean is_active
        datetime created_at
        datetime updated_at
    }

    followup_schedules {
        uuid id PK
        uuid tenant_id
        uuid patient_id FK
        uuid rule_id FK
        datetime visit_date
        datetime scheduled_for
        string status
        string token_code UK
        string discount_code
        text last_error
        datetime created_at
        datetime updated_at
    }

    return_conversions {
        uuid id PK
        uuid tenant_id
        uuid schedule_id FK
        uuid patient_id FK
        datetime converted_at
        decimal revenue_amount
        decimal cost_amount
        text notes
        datetime created_at
        datetime updated_at
    }

    activity_logs {
        uuid id PK
        uuid tenant_id
        string actor_type
        string actor_id
        string action
        text description
        uuid correlation_id
        uuid event_id
        json metadata_json
        datetime created_at
        datetime updated_at
    }

    processed_events {
        uuid event_id PK
        string event_name
        uuid tenant_id
        uuid correlation_id
        datetime processed_at
    }

    patients ||--o{ followup_schedules : "has"
    retention_rules ||--o{ followup_schedules : "triggers"
    followup_schedules ||--o| return_conversions : "converts_to"
    patients ||--o{ return_conversions : "generates"
```

### ۳.۳. ERD دیتابیس `notification_db`

```mermaid
erDiagram
    tenant_snapshots {
        uuid tenant_id PK
        string tenant_name
        string slug
        boolean is_active
        string subscription_status
        string plan_code
        int monthly_notification_quota
        int used_monthly_quota
        datetime synced_at
    }

    notification_preferences {
        uuid id PK
        uuid tenant_id
        string recipient_phone
        string recipient_email
        boolean allow_sms
        boolean allow_email
        boolean allow_push
        boolean opted_out
        int monthly_limit
        string unsubscribe_token UK
        datetime created_at
        datetime updated_at
    }

    message_dispatches {
        uuid id PK
        uuid tenant_id
        uuid recall_task_id "Logical ref to FollowUpSchedule"
        uuid customer_id "Logical ref to Patient"
        string recipient_phone
        string recipient_email
        string channel
        string template_code
        json payload_json
        text rendered_body
        string status
        string provider
        string provider_message_id
        int retry_count
        text error_message
        datetime sent_at
        datetime created_at
        datetime updated_at
    }

    delivery_logs {
        uuid id PK
        uuid tenant_id
        uuid dispatch_id FK
        int attempt_number
        string provider
        string status
        string provider_message_id
        string response_code
        text detail
        datetime created_at
        datetime updated_at
    }

    activity_logs {
        uuid id PK
        uuid tenant_id
        string actor_type
        string actor_id
        string action
        text description
        uuid correlation_id
        uuid event_id
        json metadata_json
        datetime created_at
        datetime updated_at
    }

    processed_events {
        uuid event_id PK
        string event_name
        uuid tenant_id
        uuid correlation_id
        datetime processed_at
    }

    message_dispatches ||--o{ delivery_logs : "logs"
```
