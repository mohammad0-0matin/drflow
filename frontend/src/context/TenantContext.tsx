import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";
import {
  GatewayConnectionError,
  gatewayApi,
  getLastCorrelationId,
  subscribeCorrelationId,
} from "../lib/api";
import {
  DEMO_PLANS,
  DEMO_SUBSCRIPTIONS,
  DEMO_TENANTS,
  DEMO_TENANT_A_ID,
} from "../lib/demoData";
import type { Subscription, SubscriptionPlan, Tenant } from "../lib/types";

interface TenantContextValue {
  tenants: Tenant[];
  activeTenantId: string;
  activeTenant: Tenant | null;
  plans: SubscriptionPlan[];
  subscriptions: Subscription[];
  activeSubscription: Subscription | null;
  isDemoMode: boolean;
  connectionNotice: string | null;
  loading: boolean;
  lastCorrelationId: string | null;
  setActiveTenantId: (id: string) => void;
  retryLiveConnection: () => Promise<void>;
  refreshTenantData: () => Promise<void>;
  createTenant: (name: string, slug: string) => Promise<Tenant>;
  createSubscription: (planId: string, status: string) => Promise<Subscription>;
  activateSubscription: (subscriptionId: string) => Promise<void>;
  suspendSubscription: (subscriptionId: string, reason?: string) => Promise<void>;
}

const TenantContext = createContext<TenantContextValue | null>(null);

export function TenantProvider({ children }: { children: ReactNode }) {
  const [tenants, setTenants] = useState<Tenant[]>(DEMO_TENANTS);
  const [activeTenantId, setActiveTenantIdState] = useState<string>(DEMO_TENANT_A_ID);
  const [plans, setPlans] = useState<SubscriptionPlan[]>(DEMO_PLANS);
  const [subscriptions, setSubscriptions] = useState<Subscription[]>(DEMO_SUBSCRIPTIONS);
  const [isDemoMode, setIsDemoMode] = useState<boolean>(false);
  const [connectionNotice, setConnectionNotice] = useState<string | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [lastCorrelationId, setLastCorrelationId] = useState<string | null>(
    getLastCorrelationId()
  );

  useEffect(() => {
    return subscribeCorrelationId((id) => setLastCorrelationId(id));
  }, []);

  const loadSubscriptionsForTenant = useCallback(
    async (tenantId: string, demoActive: boolean) => {
      if (demoActive) return;
      try {
        const subs = await gatewayApi.listSubscriptions(tenantId);
        setSubscriptions((prev) => {
          const others = prev.filter((s) => s.tenant_id !== tenantId);
          return [...subs, ...others];
        });
      } catch (err) {
        if (err instanceof GatewayConnectionError) {
          setIsDemoMode(true);
          setConnectionNotice(
            "اتصال به API Gateway برقرار نشد؛ رابط کاربری در حالت دموی تعاملی اجرا می‌شود."
          );
        }
      }
    },
    []
  );

  const bootstrap = useCallback(async () => {
    setLoading(true);
    try {
      const [liveTenants, livePlans] = await Promise.all([
        gatewayApi.listTenants(),
        gatewayApi.listPlans(),
      ]);
      setIsDemoMode(false);
      setConnectionNotice(null);
      setTenants(liveTenants);
      setPlans(livePlans.length > 0 ? livePlans : DEMO_PLANS);

      const resolvedTenantId =
        liveTenants.find((t) => t.id === activeTenantId)?.id ||
        liveTenants[0]?.id ||
        "";
      if (resolvedTenantId) {
        setActiveTenantIdState(resolvedTenantId);
        await loadSubscriptionsForTenant(resolvedTenantId, false);
      } else {
        setSubscriptions([]);
      }
    } catch (err) {
      if (err instanceof GatewayConnectionError) {
        setIsDemoMode(true);
        setConnectionNotice(
          "اتصال به API Gateway برقرار نشد؛ رابط کاربری در حالت دموی تعاملی اجرا می‌شود."
        );
        setTenants(DEMO_TENANTS);
        setPlans(DEMO_PLANS);
        setSubscriptions(DEMO_SUBSCRIPTIONS);
        setActiveTenantIdState(DEMO_TENANT_A_ID);
      } else {
        setConnectionNotice(
          err instanceof Error ? err.message : "خطا در دریافت اطلاعات اولیه سازمان‌ها"
        );
      }
    } finally {
      setLoading(false);
    }
  }, [activeTenantId, loadSubscriptionsForTenant]);

  useEffect(() => {
    void bootstrap();
    // run once on mount
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const setActiveTenantId = useCallback(
    (id: string) => {
      setActiveTenantIdState(id);
      if (!isDemoMode && id) {
        void loadSubscriptionsForTenant(id, false);
      }
    },
    [isDemoMode, loadSubscriptionsForTenant]
  );

  const refreshTenantData = useCallback(async () => {
    if (!isDemoMode && activeTenantId) {
      await loadSubscriptionsForTenant(activeTenantId, false);
    }
  }, [activeTenantId, isDemoMode, loadSubscriptionsForTenant]);

  const createTenant = useCallback(
    async (name: string, slug: string): Promise<Tenant> => {
      if (isDemoMode) {
        const created: Tenant = {
          id: crypto.randomUUID ? crypto.randomUUID() : `demo-${Date.now()}`,
          name,
          slug,
          timezone: "Asia/Tehran",
          locale: "fa-IR",
          is_active: true,
          created_at: new Date().toISOString(),
          updated_at: new Date().toISOString(),
        };
        setTenants((prev) => [created, ...prev]);
        setActiveTenantIdState(created.id);
        return created;
      }
      const created = await gatewayApi.createTenant({ name, slug });
      setTenants((prev) => [created, ...prev]);
      setActiveTenantIdState(created.id);
      return created;
    },
    [isDemoMode]
  );

  const createSubscription = useCallback(
    async (planId: string, status: string): Promise<Subscription> => {
      if (isDemoMode) {
        const planObj = plans.find((p) => p.id === planId) || plans[0];
        const created: Subscription = {
          id: `sub-${Date.now()}`,
          tenant_id: activeTenantId,
          plan: planId,
          plan_detail: planObj,
          status: status as Subscription["status"],
          starts_at: new Date().toISOString(),
          ends_at: new Date(Date.now() + 30 * 86400 * 1000).toISOString(),
          used_quota: 0,
          remaining_quota: planObj?.message_quota ?? 1000,
          created_at: new Date().toISOString(),
        };
        setSubscriptions((prev) => [created, ...prev]);
        return created;
      }
      const created = await gatewayApi.createSubscription(activeTenantId, {
        plan: planId,
        status,
      });
      setSubscriptions((prev) => [created, ...prev]);
      return created;
    },
    [activeTenantId, isDemoMode, plans]
  );

  const activateSubscription = useCallback(
    async (subscriptionId: string) => {
      if (isDemoMode) {
        setSubscriptions((prev) =>
          prev.map((s) => (s.id === subscriptionId ? { ...s, status: "active" } : s))
        );
        return;
      }
      const updated = await gatewayApi.activateSubscription(activeTenantId, subscriptionId);
      setSubscriptions((prev) =>
        prev.map((s) => (s.id === subscriptionId ? updated : s))
      );
    },
    [activeTenantId, isDemoMode]
  );

  const suspendSubscription = useCallback(
    async (subscriptionId: string, reason = "admin_suspended") => {
      if (isDemoMode) {
        setSubscriptions((prev) =>
          prev.map((s) => (s.id === subscriptionId ? { ...s, status: "suspended" } : s))
        );
        return;
      }
      const updated = await gatewayApi.suspendSubscription(
        activeTenantId,
        subscriptionId,
        reason
      );
      setSubscriptions((prev) =>
        prev.map((s) => (s.id === subscriptionId ? updated : s))
      );
    },
    [activeTenantId, isDemoMode]
  );

  const activeTenant = useMemo(
    () => tenants.find((t) => t.id === activeTenantId) || null,
    [tenants, activeTenantId]
  );

  const tenantSubscriptions = useMemo(
    () => subscriptions.filter((s) => s.tenant_id === activeTenantId),
    [subscriptions, activeTenantId]
  );

  const activeSubscription = useMemo(
    () =>
      tenantSubscriptions.find((s) => s.status === "active" || s.status === "trial") ||
      tenantSubscriptions[0] ||
      null,
    [tenantSubscriptions]
  );

  return (
    <TenantContext.Provider
      value={{
        tenants,
        activeTenantId,
        activeTenant,
        plans,
        subscriptions: tenantSubscriptions,
        activeSubscription,
        isDemoMode,
        connectionNotice,
        loading,
        lastCorrelationId,
        setActiveTenantId,
        retryLiveConnection: bootstrap,
        refreshTenantData,
        createTenant,
        createSubscription,
        activateSubscription,
        suspendSubscription,
      }}
    >
      {children}
    </TenantContext.Provider>
  );
}

export function useTenant() {
  const ctx = useContext(TenantContext);
  if (!ctx) throw new Error("useTenant must be used inside TenantProvider");
  return ctx;
}
