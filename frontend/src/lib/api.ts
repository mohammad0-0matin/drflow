import type {
  FollowUpSchedule,
  GatewayActivityLog,
  MessageDispatch,
  NotificationPreference,
  Patient,
  PublicFollowUpDetail,
  RetentionRule,
  ROIMetrics,
  ServiceActivityLog,
  ServicesHealthResponse,
  Subscription,
  SubscriptionPlan,
  Tenant,
  TenantUser,
} from "./types";

export const API_GATEWAY_URL = (
  import.meta.env.VITE_API_GATEWAY_URL || "http://localhost:8000"
).replace(/\/+$/, "");

export class GatewayConnectionError extends Error {
  constructor(message: string) {
    super(message);
    this.name = "GatewayConnectionError";
  }
}

export class GatewayApiError extends Error {
  status: number;
  correlationId: string | null;

  constructor(message: string, status: number, correlationId: string | null = null) {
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
}

async function gatewayFetch<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const correlationId = generateCorrelationId();
  const headers: Record<string, string> = {
    "X-Correlation-ID": correlationId,
  };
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

  const respCorrelation = response.headers.get("X-Correlation-ID") || correlationId;
  notifyCorrelationId(respCorrelation);

  const isJson = response.headers.get("content-type")?.includes("application/json");
  const data = isJson ? await response.json() : null;

  if (!response.ok) {
    const detail =
      (data && (data.detail || data.message)) ||
      `خطای درخواست (${response.status})`;
    throw new GatewayApiError(String(detail), response.status, respCorrelation);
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
  // Gateway & Health
  getServicesHealth: () => gatewayFetch<ServicesHealthResponse>("/api/gateway/services-health/"),
  getGatewayActivityLogs: (tenantId?: string | null) =>
    gatewayFetch<{ count: number; results: GatewayActivityLog[] }>(
      `/api/gateway/activity-logs/${tenantId ? `?tenant_id=${encodeURIComponent(tenantId)}` : ""}`
    ).then((r) => r.results),

  // Tenant & Subscription Service
  listTenants: () => gatewayFetch<Tenant[] | Paginated<Tenant>>("/api/tenants/").then(unwrapResults),
  createTenant: (body: { name: string; slug: string }) =>
    gatewayFetch<Tenant>("/api/tenants/", { method: "POST", body }),
  listPlans: () =>
    gatewayFetch<SubscriptionPlan[] | Paginated<SubscriptionPlan>>("/api/plans/").then(unwrapResults),
  listUsers: (tenantId: string) =>
    gatewayFetch<TenantUser[] | Paginated<TenantUser>>("/api/users/", { tenantId }).then(unwrapResults),
  createUser: (
    tenantId: string,
    body: { full_name: string; phone?: string; email?: string; role: string }
  ) => gatewayFetch<TenantUser>("/api/users/", { method: "POST", tenantId, body }),
  listSubscriptions: (tenantId: string) =>
    gatewayFetch<Subscription[] | Paginated<Subscription>>("/api/subscriptions/", { tenantId }).then(
      unwrapResults
    ),
  createSubscription: (
    tenantId: string,
    body: { plan: string; status: string }
  ) =>
    gatewayFetch<Subscription>("/api/subscriptions/", {
      method: "POST",
      tenantId,
      body,
    }),
  activateSubscription: (tenantId: string, subscriptionId: string, durationDays = 30) =>
    gatewayFetch<Subscription>(`/api/subscriptions/${subscriptionId}/activate/`, {
      method: "POST",
      tenantId,
      body: { duration_days: durationDays },
    }),
  suspendSubscription: (tenantId: string, subscriptionId: string, reason = "admin_suspended") =>
    gatewayFetch<Subscription>(`/api/subscriptions/${subscriptionId}/suspend/`, {
      method: "POST",
      tenantId,
      body: { reason },
    }),

  // Retention Engine Service
  listPatients: (tenantId: string) =>
    gatewayFetch<Patient[] | Paginated<Patient>>("/api/patients/", { tenantId }).then(unwrapResults),
  createPatient: (
    tenantId: string,
    body: { full_name: string; phone: string; email?: string; external_ref?: string }
  ) => gatewayFetch<Patient>("/api/patients/", { method: "POST", tenantId, body }),
  listRules: (tenantId: string) =>
    gatewayFetch<RetentionRule[] | Paginated<RetentionRule>>("/api/retention-rules/", {
      tenantId,
    }).then(unwrapResults),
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
    gatewayFetch<FollowUpSchedule[] | Paginated<FollowUpSchedule>>("/api/schedules/", {
      tenantId,
    }).then(unwrapResults),
  registerVisit: (tenantId: string, body: { patient_id: string; rule_id?: string }) =>
    gatewayFetch<{ created_count: number; schedules: FollowUpSchedule[] }>("/api/visits/", {
      method: "POST",
      tenantId,
      body,
    }),
  processDueSchedules: (tenantId: string) =>
    gatewayFetch<{
      queued_count: number;
      cancelled_opted_out_count: number;
      skipped_suspended_count: number;
    }>("/api/schedules/process-due/", {
      method: "POST",
      tenantId,
      body: {},
    }),
  getRoiAnalytics: (tenantId: string) =>
    gatewayFetch<ROIMetrics>("/api/analytics/roi/", { tenantId }),

  // Notification Service
  listDispatches: (tenantId: string) =>
    gatewayFetch<MessageDispatch[] | Paginated<MessageDispatch>>("/api/dispatches/", {
      tenantId,
    }).then(unwrapResults),
  retryDispatch: (tenantId: string, dispatchId: string) =>
    gatewayFetch<MessageDispatch>(`/api/dispatches/${dispatchId}/retry/`, {
      method: "POST",
      tenantId,
      body: { clear_simulated_failure: true },
    }),
  markDelivered: (tenantId: string, dispatchId: string) =>
    gatewayFetch<MessageDispatch>(`/api/dispatches/${dispatchId}/mark-delivered/`, {
      method: "POST",
      tenantId,
      body: {},
    }),
  listPreferences: (tenantId: string) =>
    gatewayFetch<NotificationPreference[] | Paginated<NotificationPreference>>("/api/preferences/", {
      tenantId,
    }).then(unwrapResults),

  // Service Activity Logs (via Gateway prefix)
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

  // Public User / Patient Endpoints (No X-Tenant-ID needed)
  getPublicFollowUp: (tokenCode: string) =>
    gatewayFetch<PublicFollowUpDetail>(
      `/api/public/followups/${encodeURIComponent(tokenCode.trim())}/`
    ),
  confirmPublicFollowUp: (
    tokenCode: string,
    body: { revenue_amount: string; notes?: string }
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
