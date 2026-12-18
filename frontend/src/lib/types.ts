export interface Tenant {
  id: string;
  name: string;
  slug: string;
  business_category?: string;
  requires_prepayment?: boolean;
  prepayment_amount?: string;
  timezone: string;
  locale: string;
  is_active: boolean;
  created_at: string;
  updated_at: string;
}

export interface TenantUser {
  id: string;
  tenant_id: string;
  full_name: string;
  phone: string;
  email: string;
  role: "admin" | "manager" | "staff" | "viewer";
  is_active: boolean;
  created_at: string;
}

export interface SubscriptionPlan {
  id: string;
  name: string;
  code: string;
  monthly_price: string;
  message_quota: number;
  max_users: number;
  max_customers: number;
  features_json: Record<string, unknown>;
  is_active: boolean;
}

export interface Subscription {
  id: string;
  tenant_id: string;
  plan: string;
  plan_detail?: SubscriptionPlan;
  status: "trial" | "active" | "suspended" | "expired";
  starts_at: string;
  ends_at: string;
  used_quota: number;
  extra_quota?: number;
  total_quota?: number;
  remaining_quota: number;
  created_at: string;
}

export interface Patient {
  id: string;
  tenant_id: string;
  full_name: string;
  phone: string;
  email: string;
  opted_out: boolean;
  external_ref: string;
  created_at: string;
}

export interface RetentionRule {
  id: string;
  tenant_id: string;
  title: string;
  category: string;
  trigger_after_days: number;
  discount_code_prefix: string;
  channel: "sms" | "email" | "in_app";
  template_code: string;
  estimated_cost: string;
  is_active: boolean;
  created_at: string;
}

export interface FollowUpSchedule {
  id: string;
  tenant_id: string;
  patient: string;
  patient_name: string;
  rule: string;
  rule_title: string;
  source_appointment?: string | null;
  visit_date: string;
  scheduled_for: string;
  status:
    | "pending"
    | "queued"
    | "sent"
    | "converted"
    | "cancelled"
    | "paused"
    | "dropped";
  token_code: string;
  discount_code: string;
  is_no_show_recovery?: boolean;
  expires_at?: string | null;
  last_error: string;
  created_at: string;
}

export interface PublicFollowUpDetail {
  schedule_id: string;
  tenant_id: string;
  clinic_name: string;
  patient_name: string;
  rule_title: string;
  category: string;
  scheduled_for: string;
  status: string;
  token_code: string;
  discount_code: string;
  converted: boolean;
}

export interface ROIMetrics {
  tenant_id: string;
  total_schedules: number;
  status_breakdown: Record<string, number>;
  converted_count: number;
  conversion_rate_percent: number;
  total_revenue: string;
  total_cost: string;
  net_profit: string;
  roi_percent: number;
}

export interface DeliveryLog {
  id: string;
  tenant_id: string;
  dispatch: string;
  attempt_number: number;
  provider: string;
  status: string;
  provider_message_id: string;
  response_code: string;
  detail: string;
  created_at: string;
}

export interface MessageDispatch {
  id: string;
  tenant_id: string;
  recall_task_id: string | null;
  recipient_phone: string;
  recipient_email: string;
  channel: "sms" | "email" | "push" | "in_app";
  template_code: string;
  rendered_body: string;
  status: "queued" | "sent" | "delivered" | "failed" | "blocked";
  provider: string;
  provider_message_id: string;
  retry_count: number;
  error_message: string;
  sent_at: string | null;
  created_at: string;
  delivery_logs: DeliveryLog[];
}

export interface NotificationPreference {
  id: string;
  tenant_id: string;
  recipient_phone: string;
  recipient_email: string;
  allow_sms: boolean;
  allow_email: boolean;
  allow_push: boolean;
  opted_out: boolean;
  monthly_limit: number;
  unsubscribe_token: string;
  updated_at: string;
}

export interface ServiceActivityLog {
  id: string;
  tenant_id: string;
  actor_type: string;
  actor_id: string;
  action: string;
  description: string;
  correlation_id: string | null;
  event_id: string | null;
  metadata_json: Record<string, unknown>;
  created_at: string;
}

export interface GatewayActivityLog {
  timestamp: string;
  method: string;
  path: string;
  target_service: string;
  upstream_url: string;
  status_code: number;
  duration_ms: number;
  correlation_id: string;
  tenant_id: string | null;
  actor_id: string | null;
  error: string | null;
}

export interface ServicesHealthResponse {
  gateway: string;
  status: string;
  correlation_id: string;
  services: Record<
    string,
    {
      status: string;
      http_status: number;
      detail?: Record<string, unknown>;
      error?: string;
    }
  >;
}

export interface AuthUser {
  id: string;
  phone: string;
  full_name: string;
  is_platform_admin: boolean;
  tenant_id: string | null;
  tenant_ids?: string[];
  tenant_name: string;
  has_password: boolean;
  is_active: boolean;
  created_at: string;
}

export interface AuthMeResponse {
  user: AuthUser;
  is_platform_admin?: boolean;
  tenant_id?: string | null;
  tenant_ids?: string[];
  subscription: Subscription | null;
}

export interface TenantCreateResponse extends Tenant {
  access_token?: string;
  token_type?: string;
  user?: AuthUser;
}

export interface PaymentTransaction {
  id: string;
  tenant_id: string;
  transaction_type: "subscription" | "appointment_prepayment";
  subscription: string | null;
  reference_id: string;
  amount: string;
  status: "pending" | "success" | "failed";
  gateway_ref: string;
  metadata_json: Record<string, unknown>;
  created_at: string;
}

export interface ServiceItem {
  id: string;
  tenant_id: string;
  title: string;
  duration_minutes: number;
  price: string;
  default_followup_days: number;
  is_active: boolean;
  created_at: string;
  updated_at: string;
}

export interface Appointment {
  id: string;
  tenant_id: string;
  patient_phone: string;
  patient_name: string;
  service: string;
  service_title: string;
  service_price: string;
  scheduled_at: string;
  status: "booked" | "completed" | "no_show" | "cancelled";
  prepayment_paid: boolean;
  prepayment_amount: string;
  payment_ref: string;
  discount_code?: string;
  notes: string;
  created_at: string;
  updated_at: string;
}

export interface BroadcastCampaign {
  id: string;
  tenant_id: string;
  title: string;
  discount_percent: number;
  discount_code: string;
  message_template: string;
  expires_at: string;
  status: "draft" | "sent" | "completed";
  target_count: number;
  excluded_opted_out_count: number;
  bookings_count: number;
  sent_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface CampaignAudiencePreview {
  total_customers: number;
  active_customers: number;
  opted_out_customers: number;
  recent_campaign_warning: boolean;
  last_campaign_sent_at: string | null;
}

export interface PublicTenant {
  tenant_id: string;
  tenant_name: string;
  slug: string;
  business_category: string;
  requires_prepayment: boolean;
  prepayment_amount: string;
  subscription_status: string;
}
