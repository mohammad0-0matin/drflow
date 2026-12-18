import type {
  Appointment,
  AuthMeResponse,
  AuthUser,
  BroadcastCampaign,
  CampaignAudiencePreview,
  FollowUpSchedule,
  GatewayActivityLog,
  MessageDispatch,
  NotificationPreference,
  Patient,
  PaymentTransaction,
  PublicFollowUpDetail,
  PublicTenant,
  RetentionRule,
  ROIMetrics,
  ServiceActivityLog,
  ServiceItem,
  ServicesHealthResponse,
  Subscription,
  SubscriptionPlan,
  Tenant,
  TenantCreateResponse,
  TenantUser,
} from "./types";

export const API_GATEWAY_URL = (
  import.meta.env.VITE_API_BASE_URL ||
  import.meta.env.VITE_API_GATEWAY_URL ||
  import.meta.env.VITE_API_URL ||
  "http://localhost:8000"
).replace(/\/+$/, "");

export const AUTH_TOKEN_STORAGE_KEY = "drflow_access_token";

export function getStoredAccessToken(): string | null {
  try {
    return localStorage.getItem(AUTH_TOKEN_STORAGE_KEY);
  } catch {
    return null;
  }
}

export function setStoredAccessToken(token: string | null): void {
  try {
    if (token) {
      localStorage.setItem(AUTH_TOKEN_STORAGE_KEY, token);
    } else {
      localStorage.removeItem(AUTH_TOKEN_STORAGE_KEY);
    }
  } catch {
    // ignore storage failures in restricted contexts
  }
}

export class GatewayConnectionError extends Error {
  constructor(message: string) {
    super(message);
    this.name = "GatewayConnectionError";
  }
}

export class GatewayApiError extends Error {
  status: number;
  correlationId: string | null;

  constructor(
    message: string,
    status: number,
    correlationId: string | null = null
  ) {
    super(message);
    this.name = "GatewayApiError";
    this.status = status;
    this.correlationId = correlationId;
  }
}

export function generateCorrelationId(): string {
  if (typeof crypto !== "undefined" && typeof crypto.randomUUID === "function") {
    return crypto.randomUUID();
  }
  return "xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx".replace(/[xy]/g, (c) => {
    const r = (Math.random() * 16) | 0;
    const v = c === "x" ? r : (r & 0x3) | 0x8;
    return v.toString(16);
  });
}

let lastCorrelationId: string | null = null;
const correlationListeners = new Set<(id: string) => void>();

export function getLastCorrelationId(): string | null {
  return lastCorrelationId;
}

export function subscribeCorrelationId(cb: (id: string) => void): () => void {
  correlationListeners.add(cb);
  return () => correlationListeners.delete(cb);
}

function notifyCorrelationId(id: string) {
  lastCorrelationId = id;
  correlationListeners.forEach((cb) => cb(id));
}

interface RequestOptions {
  method?: "GET" | "POST" | "PUT" | "PATCH" | "DELETE";
  tenantId?: string | null;
  body?: unknown;
  skipAuth?: boolean;
}

async function gatewayFetch<T>(
  path: string,
  options: RequestOptions = {}
): Promise<T> {
  const correlationId = generateCorrelationId();
  const headers: Record<string, string> = {
    "X-Correlation-ID": correlationId,
  };
  const token = !options.skipAuth ? getStoredAccessToken() : null;
  if (token) {
    headers["Authorization"] = `Bearer ${token}`;
  }
  if (options.tenantId) {
    headers["X-Tenant-ID"] = options.tenantId;
  }
  if (options.body !== undefined) {
    headers["Content-Type"] = "application/json";
  }

  let response: Response;
  try {
    response = await fetch(`${API_GATEWAY_URL}${path}`, {
      method: options.method || "GET",
      headers,
      body: options.body !== undefined ? JSON.stringify(options.body) : undefined,
    });
  } catch {
    throw new GatewayConnectionError(
      `امکان اتصال به API Gateway در آدرس ${API_GATEWAY_URL} وجود ندارد.`
    );
  }

  const respCorrelation =
    response.headers.get("X-Correlation-ID") || correlationId;
  notifyCorrelationId(respCorrelation);

  const isJson = response.headers
    .get("content-type")
    ?.includes("application/json");
  const data = isJson ? await response.json() : null;

  if (!response.ok) {
    const detail =
      (data && (data.detail || data.message)) ||
      `خطای درخواست (${response.status})`;
    throw new GatewayApiError(
      String(detail),
      response.status,
      respCorrelation
    );
  }

  return data as T;
}

interface Paginated<T> {
  count: number;
  results: T[];
}

function unwrapResults<T>(payload: T[] | Paginated<T>): T[] {
  return Array.isArray(payload) ? payload : payload.results || [];
}

export const gatewayApi = {
  // Authentication (Dual OTP + Password)
  requestOtp: (phone: string) =>
    gatewayFetch<{
      detail: string;
      phone: string;
      expires_in_seconds: number;
      debug_otp: string;
    }>("/api/auth/otp/request/", {
      method: "POST",
      body: { phone },
      skipAuth: true,
    }),

  verifyOtp: (body: {
    phone: string;
    code: string;
    full_name?: string;
  }) =>
    gatewayFetch<{
      access_token: string;
      token_type: string;
      created: boolean;
      user: AuthUser;
    }>("/api/auth/otp/verify/", {
      method: "POST",
      body,
      skipAuth: true,
    }),

  loginWithPassword: (body: { phone: string; password: string }) =>
    gatewayFetch<{
      access_token: string;
      token_type: string;
      user: AuthUser;
    }>("/api/auth/login/", {
      method: "POST",
      body,
      skipAuth: true,
    }),

  setPassword: (password: string) =>
    gatewayFetch<{ detail: string; user: AuthUser }>(
      "/api/auth/set-password/",
      {
        method: "POST",
        body: { password },
      }
    ),

  getMe: () => gatewayFetch<AuthMeResponse>("/api/auth/me/"),
  updateMe: (body: { full_name?: string; password?: string }) =>
    gatewayFetch<AuthMeResponse>("/api/auth/me/", {
      method: "PATCH",
      body,
    }),

  // Simulated Payments
  simulatePayment: (body: {
    tenant_id?: string;
    transaction_type: "subscription" | "appointment_prepayment";
    status: "success" | "failed";
    amount?: string;
    plan_id?: string;
    subscription_id?: string;
    duration_days?: number;
    reference_id?: string;
  }) =>
    gatewayFetch<{
      transaction: PaymentTransaction;
      subscription: Subscription | null;
    }>("/api/payments/simulate/", {
      method: "POST",
      tenantId: body.tenant_id,
      body,
    }),

  // Gateway & Platform Admin Only
  getServicesHealth: () =>
    gatewayFetch<ServicesHealthResponse>("/api/gateway/services-health/"),
  getGatewayActivityLogs: (tenantId?: string | null) =>
    gatewayFetch<{ count: number; results: GatewayActivityLog[] }>(
      `/api/gateway/activity-logs/${
        tenantId ? `?tenant_id=${encodeURIComponent(tenantId)}` : ""
      }`
    ).then((r) => r.results),

  // Tenant & Subscription Service
  listTenants: () =>
    gatewayFetch<Tenant[] | Paginated<Tenant>>("/api/tenants/").then(
      unwrapResults
    ),
  createTenant: (body: {
    name: string;
    slug: string;
    business_category?: string;
    requires_prepayment?: boolean;
    prepayment_amount?: string;
    owner_phone?: string;
  }) =>
    gatewayFetch<TenantCreateResponse>("/api/tenants/", {
      method: "POST",
      body,
    }),
  getMyTenants: () =>
    gatewayFetch<{
      count: number;
      results: Tenant[];
      active_tenant_id?: string | null;
    }>("/api/tenants/my/"),
  updateMyTenant: (
    body: Partial<{
      name: string;
      business_category: string;
      requires_prepayment: boolean;
      prepayment_amount: string;
    }>,
    tenantId?: string
  ) =>
    gatewayFetch<Tenant>(
      tenantId ? `/api/tenants/my/?tenant_id=${encodeURIComponent(tenantId)}` : "/api/tenants/my/",
      {
        method: "PATCH",
        tenantId,
        body,
      }
    ),
  getMyTenantSettings: (tenantId: string) =>
    gatewayFetch<Tenant>(`/api/tenant-service/tenants/${tenantId}/`, {
      tenantId,
    }),
  updateMyTenantSettings: (
    tenantId: string,
    body: Partial<{
      name: string;
      business_category: string;
      requires_prepayment: boolean;
      prepayment_amount: string;
    }>
  ) =>
    gatewayFetch<Tenant>(`/api/tenant-service/tenants/${tenantId}/`, {
      method: "PATCH",
      tenantId,
      body,
    }),
  listPlans: () =>
    gatewayFetch<SubscriptionPlan[] | Paginated<SubscriptionPlan>>(
      "/api/plans/"
    ).then(unwrapResults),
  createPlan: (body: {
    name: string;
    code: string;
    monthly_price: string;
    message_quota: number;
    max_users: number;
    max_customers: number;
  }) =>
    gatewayFetch<SubscriptionPlan>("/api/plans/", { method: "POST", body }),
  listUsers: (tenantId: string) =>
    gatewayFetch<TenantUser[] | Paginated<TenantUser>>("/api/users/", {
      tenantId,
    }).then(unwrapResults),
  createUser: (
    tenantId: string,
    body: { full_name: string; phone?: string; email?: string; role: string }
  ) =>
    gatewayFetch<TenantUser>("/api/users/", {
      method: "POST",
      tenantId,
      body,
    }),
  listSubscriptions: (tenantId: string) =>
    gatewayFetch<Subscription[] | Paginated<Subscription>>(
      "/api/subscriptions/",
      { tenantId }
    ).then(unwrapResults),
  createSubscription: (
    tenantId: string,
    body: { plan: string; status: string }
  ) =>
    gatewayFetch<Subscription>("/api/subscriptions/", {
      method: "POST",
      tenantId,
      body,
    }),
  activateSubscription: (
    tenantId: string,
    subscriptionId: string,
    durationDays = 30
  ) =>
    gatewayFetch<Subscription>(
      `/api/subscriptions/${subscriptionId}/activate/`,
      {
        method: "POST",
        tenantId,
        body: { duration_days: durationDays },
      }
    ),
  suspendSubscription: (
    tenantId: string,
    subscriptionId: string,
    reason = "admin_suspended"
  ) =>
    gatewayFetch<Subscription>(
      `/api/subscriptions/${subscriptionId}/suspend/`,
      {
        method: "POST",
        tenantId,
        body: { reason },
      }
    ),

  // Retention Engine Service (Tenant Panel)
  listServices: (tenantId: string) =>
    gatewayFetch<ServiceItem[] | Paginated<ServiceItem>>("/api/services/", {
      tenantId,
    }).then(unwrapResults),
  createService: (
    tenantId: string,
    body: {
      title: string;
      duration_minutes: number;
      price: string;
      default_followup_days: number;
      is_active?: boolean;
    }
  ) =>
    gatewayFetch<ServiceItem>("/api/services/", {
      method: "POST",
      tenantId,
      body,
    }),
  updateService: (
    tenantId: string,
    serviceId: string,
    body: Partial<{
      title: string;
      duration_minutes: number;
      price: string;
      default_followup_days: number;
      is_active: boolean;
    }>
  ) =>
    gatewayFetch<ServiceItem>(`/api/services/${serviceId}/`, {
      method: "PATCH",
      tenantId,
      body,
    }),
  listAppointments: (
    tenantId: string,
    statusFilter?: string,
    startDate?: string,
    endDate?: string
  ) => {
    const params = new URLSearchParams();
    if (statusFilter) params.set("status", statusFilter);
    if (startDate) params.set("start_date", startDate);
    if (endDate) params.set("end_date", endDate);
    const qs = params.toString();
    return gatewayFetch<Appointment[] | Paginated<Appointment>>(
      `/api/appointments/${qs ? `?${qs}` : ""}`,
      { tenantId }
    ).then(unwrapResults);
  },
  createManualAppointment: (
    tenantId: string,
    body: {
      service_id: string;
      patient_name: string;
      patient_phone: string;
      scheduled_at: string;
      prepayment_paid?: boolean;
      notes?: string;
    }
  ) =>
    gatewayFetch<Appointment>("/api/appointments/", {
      method: "POST",
      tenantId,
      body,
    }),
  updateAppointmentStatus: (
    tenantId: string,
    appointmentId: string,
    body: { status: "completed" | "no_show" | "cancelled"; no_show_expire_days?: number }
  ) =>
    gatewayFetch<{
      appointment: Appointment;
      followup_schedule: FollowUpSchedule | null;
    }>(`/api/appointments/${appointmentId}/status/`, {
      method: "POST",
      tenantId,
      body,
    }),
  listPatients: (tenantId: string) =>
    gatewayFetch<Patient[] | Paginated<Patient>>("/api/patients/", {
      tenantId,
    }).then(unwrapResults),
  createPatient: (
    tenantId: string,
    body: {
      full_name: string;
      phone: string;
      email?: string;
      external_ref?: string;
    }
  ) =>
    gatewayFetch<Patient>("/api/patients/", {
      method: "POST",
      tenantId,
      body,
    }),
  listRules: (tenantId: string) =>
    gatewayFetch<RetentionRule[] | Paginated<RetentionRule>>(
      "/api/retention-rules/",
      { tenantId }
    ).then(unwrapResults),
  createRule: (
    tenantId: string,
    body: {
      title: string;
      category: string;
      trigger_after_days: number;
      discount_code_prefix: string;
      channel: string;
      estimated_cost: string;
    }
  ) =>
    gatewayFetch<RetentionRule>("/api/retention-rules/", {
      method: "POST",
      tenantId,
      body,
    }),
  listSchedules: (tenantId: string) =>
    gatewayFetch<FollowUpSchedule[] | Paginated<FollowUpSchedule>>(
      "/api/schedules/",
      { tenantId }
    ).then(unwrapResults),
  registerVisit: (
    tenantId: string,
    body: { patient_id: string; rule_id?: string }
  ) =>
    gatewayFetch<{ created_count: number; schedules: FollowUpSchedule[] }>(
      "/api/visits/",
      {
        method: "POST",
        tenantId,
        body,
      }
    ),
  processDueSchedules: (tenantId: string) =>
    gatewayFetch<{
      queued_count: number;
      cancelled_opted_out_count: number;
      skipped_suspended_count: number;
      dropped_count?: number;
    }>("/api/schedules/process-due/", {
      method: "POST",
      tenantId,
      body: {},
    }),
  markScheduleDropped: (tenantId: string, scheduleId: string) =>
    gatewayFetch<FollowUpSchedule>(`/api/schedules/${scheduleId}/mark-dropped/`, {
      method: "POST",
      tenantId,
      body: {},
    }),
  getRoiAnalytics: (tenantId: string) =>
    gatewayFetch<ROIMetrics>("/api/analytics/roi/", { tenantId }),

  // Notification Service
  listDispatches: (tenantId: string) =>
    gatewayFetch<MessageDispatch[] | Paginated<MessageDispatch>>(
      "/api/dispatches/",
      { tenantId }
    ).then(unwrapResults),
  retryDispatch: (tenantId: string, dispatchId: string) =>
    gatewayFetch<MessageDispatch>(`/api/dispatches/${dispatchId}/retry/`, {
      method: "POST",
      tenantId,
      body: { clear_simulated_failure: true },
    }),
  markDelivered: (tenantId: string, dispatchId: string) =>
    gatewayFetch<MessageDispatch>(
      `/api/dispatches/${dispatchId}/mark-delivered/`,
      {
        method: "POST",
        tenantId,
        body: {},
      }
    ),
  listPreferences: (tenantId: string) =>
    gatewayFetch<NotificationPreference[] | Paginated<NotificationPreference>>(
      "/api/preferences/",
      { tenantId }
    ).then(unwrapResults),

  // Service Activity Logs (Platform Admin only in UI via Gateway prefix)
  listServiceActivityLogs: (
    tenantId: string,
    service: "tenant" | "retention" | "notification"
  ) => {
    const prefixMap = {
      tenant: "/api/tenant-service/activity-logs/",
      retention: "/api/retention-service/activity-logs/",
      notification: "/api/notification-service/activity-logs/",
    };
    return gatewayFetch<ServiceActivityLog[] | Paginated<ServiceActivityLog>>(
      prefixMap[service],
      { tenantId }
    ).then(unwrapResults);
  },

  listCampaigns: (tenantId: string) =>
    gatewayFetch<BroadcastCampaign[] | Paginated<BroadcastCampaign>>(
      "/api/campaigns/",
      { tenantId }
    ).then(unwrapResults),
  getCampaignAudiencePreview: (tenantId: string) =>
    gatewayFetch<CampaignAudiencePreview>(
      "/api/campaigns/audience-preview/",
      { tenantId }
    ),
  createCampaign: (
    tenantId: string,
    body: {
      title: string;
      discount_percent: number;
      discount_code?: string;
      message_template: string;
      duration_days?: number;
      expires_at?: string;
    }
  ) =>
    gatewayFetch<BroadcastCampaign>("/api/campaigns/", {
      method: "POST",
      tenantId,
      body,
    }),

  // Customer Booking & Public User Endpoints
  listPublicTenants: () =>
    gatewayFetch<{ count: number; results: PublicTenant[] }>(
      "/api/public/tenants/"
    ),
  listPublicTenantServices: (tenantId: string) =>
    gatewayFetch<{ count: number; results: ServiceItem[] }>(
      `/api/public/tenants/${encodeURIComponent(tenantId)}/services/`
    ),
  bookAppointment: (body: {
    tenant_id: string;
    service_id: string;
    scheduled_at: string;
    patient_phone?: string;
    patient_name: string;
    prepayment_paid: boolean;
    payment_ref?: string;
    discount_code?: string;
    notes?: string;
  }) =>
    gatewayFetch<Appointment>("/api/appointments/book/", {
      method: "POST",
      tenantId: body.tenant_id,
      body,
    }),
  listMyAppointments: () =>
    gatewayFetch<{ count: number; results: Appointment[] }>(
      "/api/appointments/my/"
    ),

  getPublicFollowUp: (tokenCode: string) =>
    gatewayFetch<PublicFollowUpDetail>(
      `/api/public/followups/${encodeURIComponent(tokenCode.trim())}/`
    ),
  confirmPublicFollowUp: (
    tokenCode: string,
    body: { revenue_amount?: string; notes?: string }
  ) =>
    gatewayFetch<{ detail: string; conversion: unknown }>(
      `/api/public/followups/${encodeURIComponent(tokenCode.trim())}/confirm/`,
      { method: "POST", body }
    ),
  publicUnsubscribeByToken: (token: string) =>
    gatewayFetch<{ detail: string; tenant_id: string; opted_out: boolean }>(
      `/api/public/unsubscribe/${encodeURIComponent(token.trim())}/`,
      { method: "POST", body: {} }
    ),
  publicUnsubscribeByContact: (body: {
    tenant_id: string;
    recipient_phone?: string;
    recipient_email?: string;
  }) =>
    gatewayFetch<{ detail: string; tenant_id: string; opted_out: boolean }>(
      "/api/public/unsubscribe/",
      { method: "POST", body }
    ),
};
