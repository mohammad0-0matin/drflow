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
import { useAuth } from "./AuthContext";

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
  createTenant: (body: {
    name: string;
    slug: string;
    business_category?: string;
    requires_prepayment?: boolean;
    prepayment_amount?: string;
    owner_phone?: string;
  }) => Promise<Tenant>;
  updateTenantSettings: (
    tenantId: string,
    body: Partial<{
      name: string;
      business_category: string;
      requires_prepayment: boolean;
      prepayment_amount: string;
    }>
  ) => Promise<Tenant>;
  createPlan: (body: {
    name: string;
    code: string;
    monthly_price: string;
    message_quota: number;
    max_users: number;
    max_customers: number;
  }) => Promise<SubscriptionPlan>;
  createSubscription: (planId: string, status: string) => Promise<Subscription>;
  activateSubscription: (subscriptionId: string) => Promise<void>;
  suspendSubscription: (subscriptionId: string, reason?: string) => Promise<void>;
  applySubscriptionUpdate: (sub: Subscription) => void;
}

const TenantContext = createContext<TenantContextValue | null>(null);

export function TenantProvider({ children }: { children: ReactNode }) {
  const {
    user,
    loading: authLoading,
    isDemoAuth,
    applySessionUpdate,
    loginDemoUser,
  } = useAuth();
  const [tenants, setTenants] = useState<Tenant[]>([]);
  const [activeTenantId, setActiveTenantIdState] = useState<string>("");
  const [plans, setPlans] = useState<SubscriptionPlan[]>(DEMO_PLANS);
  const [subscriptions, setSubscriptions] = useState<Subscription[]>([]);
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
      if (demoActive || !tenantId) return;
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
            "اتصال به سرور برقرار نشد؛ رابط کاربری در حالت دموی تعاملی اجرا می‌شود."
          );
        }
      }
    },
    []
  );

  const bootstrap = useCallback(async () => {
    if (authLoading) return;
    setLoading(true);
    try {
      if (isDemoAuth) {
        setIsDemoMode(true);
        setConnectionNotice(
          "اتصال به سرور برقرار نشد؛ رابط کاربری در حالت دموی تعاملی اجرا می‌شود."
        );
        if (user && !user.is_platform_admin) {
          if (user.tenant_id) {
            setTenants(DEMO_TENANTS.filter((t) => t.id === user.tenant_id));
            setSubscriptions(DEMO_SUBSCRIPTIONS);
            setActiveTenantIdState(user.tenant_id);
          } else {
            setTenants([]);
            setSubscriptions([]);
            setActiveTenantIdState("");
          }
        } else {
          setTenants(DEMO_TENANTS);
          setSubscriptions(DEMO_SUBSCRIPTIONS);
          setActiveTenantIdState(DEMO_TENANT_A_ID);
        }
        setLoading(false);
        return;
      }

      if (user?.is_platform_admin) {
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
          setActiveTenantIdState("");
          setSubscriptions([]);
        }
      } else if (user) {
        const [livePlans, myRes] = await Promise.all([
          gatewayApi.listPlans().catch(() => DEMO_PLANS),
          gatewayApi.getMyTenants().catch(() => ({
            count: 0,
            results: [] as Tenant[],
            active_tenant_id: user.tenant_id,
          })),
        ]);
        setPlans(livePlans.length > 0 ? livePlans : DEMO_PLANS);
        setIsDemoMode(false);
        setConnectionNotice(null);

        const ownedTenants = myRes.results || [];
        setTenants(ownedTenants);

        const resolvedTenantId =
          ownedTenants.find((t) => t.id === activeTenantId)?.id ||
          ownedTenants.find((t) => t.id === (myRes.active_tenant_id || user.tenant_id))?.id ||
          ownedTenants[0]?.id ||
          "";

        if (resolvedTenantId) {
          setActiveTenantIdState(resolvedTenantId);
          await loadSubscriptionsForTenant(resolvedTenantId, false);
        } else {
          setActiveTenantIdState("");
          setSubscriptions([]);
        }
      } else {
        // Anonymous / guest: load public tenants directory only
        const pub = await gatewayApi.listPublicTenants();
        setIsDemoMode(false);
        setConnectionNotice(null);
        if (pub.results.length > 0) {
          setTenants(
            pub.results.map((pt) => ({
              id: pt.tenant_id,
              name: pt.tenant_name,
              slug: pt.slug,
              business_category: pt.business_category,
              requires_prepayment: pt.requires_prepayment,
              prepayment_amount: pt.prepayment_amount,
              timezone: "Asia/Tehran",
              locale: "fa-IR",
              is_active: true,
              created_at: "",
              updated_at: "",
            }))
          );
          setActiveTenantIdState(pub.results[0].tenant_id);
        } else {
          setTenants([]);
          setActiveTenantIdState("");
        }
      }
    } catch (err) {
      if (err instanceof GatewayConnectionError) {
        setIsDemoMode(true);
        setConnectionNotice(
          "اتصال به سرور برقرار نشد؛ رابط کاربری در حالت دموی تعاملی اجرا می‌شود."
        );
        setPlans(DEMO_PLANS);
        if (user && !user.is_platform_admin) {
          if (user.tenant_id) {
            setTenants(DEMO_TENANTS.filter((t) => t.id === user.tenant_id));
            setSubscriptions(DEMO_SUBSCRIPTIONS);
            setActiveTenantIdState(user.tenant_id);
          } else {
            setTenants([]);
            setSubscriptions([]);
            setActiveTenantIdState("");
          }
        } else {
          setTenants(DEMO_TENANTS);
          setSubscriptions(DEMO_SUBSCRIPTIONS);
          setActiveTenantIdState(DEMO_TENANT_A_ID);
        }
      } else {
        setConnectionNotice(
          err instanceof Error ? err.message : "خطا در دریافت اطلاعات کلینیک‌ها"
        );
      }
    } finally {
      setLoading(false);
    }
  }, [
    activeTenantId,
    authLoading,
    isDemoAuth,
    loadSubscriptionsForTenant,
    user,
  ]);

  useEffect(() => {
    void bootstrap();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [authLoading, user?.id, user?.is_platform_admin, user?.tenant_id, isDemoAuth]);

  const setActiveTenantId = useCallback(
    (id: string) => {
      if (
        user &&
        !user.is_platform_admin &&
        id &&
        !tenants.some((t) => t.id === id) &&
        user.tenant_id !== id
      ) {
        return;
      }
      setActiveTenantIdState(id);
      if (!isDemoMode && id && user) {
        void loadSubscriptionsForTenant(id, false);
      }
    },
    [isDemoMode, loadSubscriptionsForTenant, tenants, user]
  );

  const refreshTenantData = useCallback(async () => {
    if (!isDemoMode && activeTenantId && user) {
      await loadSubscriptionsForTenant(activeTenantId, false);
    }
  }, [activeTenantId, isDemoMode, loadSubscriptionsForTenant, user]);

  const createTenant = useCallback(
    async (body: {
      name: string;
      slug: string;
      business_category?: string;
      requires_prepayment?: boolean;
      prepayment_amount?: string;
      owner_phone?: string;
    }): Promise<Tenant> => {
      if (isDemoMode) {
        const created: Tenant = {
          id: crypto.randomUUID ? crypto.randomUUID() : `demo-${Date.now()}`,
          name: body.name,
          slug: body.slug,
          business_category: body.business_category || "clinic",
          requires_prepayment: body.requires_prepayment ?? false,
          prepayment_amount: body.prepayment_amount || "0",
          timezone: "Asia/Tehran",
          locale: "fa-IR",
          is_active: true,
          created_at: new Date().toISOString(),
          updated_at: new Date().toISOString(),
        };
        setTenants((prev) => [created, ...prev]);
        setActiveTenantIdState(created.id);
        if (user && !user.is_platform_admin) {
          loginDemoUser({
            isPlatformAdmin: false,
            phone: user.phone,
            tenantId: created.id,
          });
        }
        return created;
      }
      const created = await gatewayApi.createTenant(body);
      setTenants((prev) => [created, ...prev]);
      setActiveTenantIdState(created.id);
      if (created.access_token) {
        await applySessionUpdate(created.access_token, created.user);
      }
      return created;
    },
    [applySessionUpdate, isDemoMode, loginDemoUser, user]
  );

  const updateTenantSettings = useCallback(
    async (
      tenantId: string,
      body: Partial<{
        name: string;
        business_category: string;
        requires_prepayment: boolean;
        prepayment_amount: string;
      }>
    ): Promise<Tenant> => {
      if (isDemoMode) {
        let updatedTenant: Tenant | null = null;
        setTenants((prev) =>
          prev.map((t) => {
            if (t.id !== tenantId) return t;
            updatedTenant = { ...t, ...body, updated_at: new Date().toISOString() };
            return updatedTenant;
          })
        );
        if (!updatedTenant) {
          throw new Error("کلینیک یافت نشد.");
        }
        return updatedTenant;
      }
      const updated = user?.is_platform_admin
        ? await gatewayApi.updateMyTenantSettings(tenantId, body)
        : await gatewayApi.updateMyTenant(body, tenantId);
      setTenants((prev) => prev.map((t) => (t.id === tenantId ? updated : t)));
      return updated;
    },
    [isDemoMode, user?.is_platform_admin]
  );

  const createPlan = useCallback(
    async (body: {
      name: string;
      code: string;
      monthly_price: string;
      message_quota: number;
      max_users: number;
      max_customers: number;
    }): Promise<SubscriptionPlan> => {
      if (isDemoMode) {
        const created: SubscriptionPlan = {
          id: `plan-${Date.now()}`,
          ...body,
          features_json: { sms: true, roi_analytics: true },
          is_active: true,
        };
        setPlans((prev) => [...prev, created]);
        return created;
      }
      const created = await gatewayApi.createPlan(body);
      setPlans((prev) => [...prev, created]);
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
          prev.map((s) =>
            s.id === subscriptionId ? { ...s, status: "active" } : s
          )
        );
        return;
      }
      const updated = await gatewayApi.activateSubscription(
        activeTenantId,
        subscriptionId
      );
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
          prev.map((s) =>
            s.id === subscriptionId ? { ...s, status: "suspended" } : s
          )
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

  const applySubscriptionUpdate = useCallback((sub: Subscription) => {
    setSubscriptions((prev) => [sub, ...prev.filter((s) => s.id !== sub.id)]);
  }, []);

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
      tenantSubscriptions.find(
        (s) => s.status === "active" || s.status === "trial"
      ) ||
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
        updateTenantSettings,
        createPlan,
        createSubscription,
        activateSubscription,
        suspendSubscription,
        applySubscriptionUpdate,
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
