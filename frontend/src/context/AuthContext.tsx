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
  GatewayApiError,
  GatewayConnectionError,
  gatewayApi,
  getStoredAccessToken,
  setStoredAccessToken,
} from "../lib/api";
import { DEMO_SUBSCRIPTIONS, DEMO_TENANTS, DEMO_TENANT_A_ID } from "../lib/demoData";
import type { AuthUser, Subscription } from "../lib/types";

const DEMO_USER_STORAGE_KEY = "drflow_demo_user";

interface AuthContextValue {
  user: AuthUser | null;
  subscription: Subscription | null;
  token: string | null;
  loading: boolean;
  isAuthenticated: boolean;
  isDemoAuth: boolean;
  requestOtp: (phone: string) => Promise<{
    detail: string;
    phone: string;
    expires_in_seconds: number;
    debug_otp: string;
  }>;
  verifyOtp: (payload: {
    phone: string;
    code: string;
    full_name?: string;
  }) => Promise<AuthUser>;
  loginWithPassword: (phone: string, password: string) => Promise<AuthUser>;
  setPassword: (password: string) => Promise<string>;
  updateProfile: (body: { full_name?: string; password?: string }) => Promise<AuthUser>;
  applySessionUpdate: (accessToken: string, updatedUser?: AuthUser) => Promise<void>;
  loginDemoUser: (options: {
    isPlatformAdmin?: boolean;
    phone?: string;
    tenantId?: string | null;
  }) => void;
  logout: () => void;
  refreshMe: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

function makeDemoUser(
  isPlatformAdmin: boolean,
  phone: string,
  fullName?: string,
  tenantId?: string | null
): AuthUser {
  const resolvedTenant = isPlatformAdmin ? null : tenantId ?? null;
  const tenantObj = resolvedTenant
    ? DEMO_TENANTS.find((t) => t.id === resolvedTenant)
    : null;
  return {
    id: isPlatformAdmin ? "demo-admin" : `demo-${phone}`,
    phone,
    full_name:
      fullName ||
      (isPlatformAdmin
        ? "مدیر کل DrFlow (دمو)"
        : resolvedTenant
          ? "مدیر کلینیک (دمو)"
          : "کاربر گرامی (دمو)"),
    is_platform_admin: isPlatformAdmin,
    tenant_id: resolvedTenant,
    tenant_name: tenantObj?.name || "",
    has_password: false,
    is_active: true,
    created_at: new Date().toISOString(),
  };
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<AuthUser | null>(null);
  const [subscription, setSubscription] = useState<Subscription | null>(null);
  const [token, setToken] = useState<string | null>(() => getStoredAccessToken());
  const [loading, setLoading] = useState<boolean>(true);
  const [isDemoAuth, setIsDemoAuth] = useState<boolean>(false);
  const [demoOtpCache, setDemoOtpCache] = useState<Record<string, string>>({});

  const refreshMe = useCallback(async () => {
    const activeToken = getStoredAccessToken();
    if (!activeToken) {
      try {
        const storedDemo = localStorage.getItem(DEMO_USER_STORAGE_KEY);
        if (storedDemo) {
          const parsed = JSON.parse(storedDemo) as AuthUser;
          setUser(parsed);
          setIsDemoAuth(true);
          if (parsed.tenant_id) {
            setSubscription(
              DEMO_SUBSCRIPTIONS.find((s) => s.tenant_id === parsed.tenant_id) ||
                null
            );
          }
          setLoading(false);
          return;
        }
      } catch {
        // ignore invalid demo cache
      }
      setUser(null);
      setSubscription(null);
      setLoading(false);
      return;
    }

    setLoading(true);
    try {
      const me = await gatewayApi.getMe();
      setUser(me.user);
      setSubscription(me.subscription);
      setIsDemoAuth(false);
      setToken(activeToken);
    } catch (err) {
      if (err instanceof GatewayApiError && (err.status === 401 || err.status === 403)) {
        setStoredAccessToken(null);
        setToken(null);
        setUser(null);
        setSubscription(null);
      } else if (err instanceof GatewayConnectionError) {
        try {
          const storedDemo = localStorage.getItem(DEMO_USER_STORAGE_KEY);
          if (storedDemo) {
            const parsed = JSON.parse(storedDemo) as AuthUser;
            setUser(parsed);
            setIsDemoAuth(true);
          }
        } catch {
          setUser(null);
        }
      }
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void refreshMe();
  }, [refreshMe]);

  const applySessionUpdate = useCallback(
    async (accessToken: string, updatedUser?: AuthUser) => {
      setStoredAccessToken(accessToken);
      setToken(accessToken);
      localStorage.removeItem(DEMO_USER_STORAGE_KEY);
      setIsDemoAuth(false);
      if (updatedUser) {
        setUser(updatedUser);
      } else {
        await refreshMe();
      }
    },
    [refreshMe]
  );

  const requestOtp = useCallback(async (phone: string) => {
    const cleanPhone = phone.trim();
    try {
      return await gatewayApi.requestOtp(cleanPhone);
    } catch (err) {
      if (err instanceof GatewayConnectionError) {
        const debugOtp = "482910";
        setDemoOtpCache((prev) => ({ ...prev, [cleanPhone]: debugOtp }));
        return {
          detail: "کد تایید ۶ رقمی در حالت دمو صادر شد (اعتبار ۵ دقیقه).",
          phone: cleanPhone,
          expires_in_seconds: 300,
          debug_otp: debugOtp,
        };
      }
      throw err;
    }
  }, []);

  const verifyOtp = useCallback(
    async (payload: {
      phone: string;
      code: string;
      full_name?: string;
    }): Promise<AuthUser> => {
      try {
        const res = await gatewayApi.verifyOtp(payload);
        setStoredAccessToken(res.access_token);
        setToken(res.access_token);
        localStorage.removeItem(DEMO_USER_STORAGE_KEY);
        setIsDemoAuth(false);
        setUser(res.user);
        try {
          const me = await gatewayApi.getMe();
          setUser(me.user);
          setSubscription(me.subscription);
          return me.user;
        } catch {
          return res.user;
        }
      } catch (err) {
        if (err instanceof GatewayConnectionError) {
          const expected = demoOtpCache[payload.phone.trim()];
          if (expected && payload.code.trim() !== expected) {
            throw new Error("کد تایید واردشده در حالت دمو نادرست است.");
          }
          const demoUser = makeDemoUser(
            false,
            payload.phone.trim(),
            payload.full_name,
            null
          );
          localStorage.setItem(DEMO_USER_STORAGE_KEY, JSON.stringify(demoUser));
          setUser(demoUser);
          setIsDemoAuth(true);
          setSubscription(null);
          return demoUser;
        }
        throw err;
      }
    },
    [demoOtpCache]
  );

  const loginWithPassword = useCallback(
    async (phone: string, password: string): Promise<AuthUser> => {
      try {
        const res = await gatewayApi.loginWithPassword({ phone, password });
        setStoredAccessToken(res.access_token);
        setToken(res.access_token);
        localStorage.removeItem(DEMO_USER_STORAGE_KEY);
        setIsDemoAuth(false);
        setUser(res.user);
        try {
          const me = await gatewayApi.getMe();
          setUser(me.user);
          setSubscription(me.subscription);
          return me.user;
        } catch {
          return res.user;
        }
      } catch (err) {
        if (err instanceof GatewayConnectionError) {
          const clean = phone.trim();
          const isAdmin = clean === "09120000000";
          const tenantId = clean === "09121002030" ? DEMO_TENANT_A_ID : null;
          const demoUser = makeDemoUser(isAdmin, clean, undefined, tenantId);
          localStorage.setItem(DEMO_USER_STORAGE_KEY, JSON.stringify(demoUser));
          setUser(demoUser);
          setIsDemoAuth(true);
          if (demoUser.tenant_id) {
            setSubscription(
              DEMO_SUBSCRIPTIONS.find((s) => s.tenant_id === demoUser.tenant_id) ||
                null
            );
          }
          return demoUser;
        }
        throw err;
      }
    },
    []
  );

  const setPassword = useCallback(async (password: string): Promise<string> => {
    try {
      const res = await gatewayApi.setPassword(password);
      setUser(res.user);
      return res.detail;
    } catch (err) {
      if (err instanceof GatewayConnectionError) {
        setUser((prev) => {
          if (!prev) return prev;
          const next = { ...prev, has_password: true };
          localStorage.setItem(DEMO_USER_STORAGE_KEY, JSON.stringify(next));
          return next;
        });
        return "رمز عبور در حالت دمو ثبت شد.";
      }
      throw err;
    }
  }, []);

  const updateProfile = useCallback(
    async (body: { full_name?: string; password?: string }): Promise<AuthUser> => {
      try {
        const res = await gatewayApi.updateMe(body);
        setUser(res.user);
        setSubscription(res.subscription);
        return res.user;
      } catch (err) {
        if (err instanceof GatewayConnectionError) {
          let nextUser: AuthUser | null = null;
          setUser((prev) => {
            if (!prev) return prev;
            nextUser = {
              ...prev,
              ...(body.full_name ? { full_name: body.full_name.trim() } : {}),
              ...(body.password ? { has_password: true } : {}),
            };
            localStorage.setItem(DEMO_USER_STORAGE_KEY, JSON.stringify(nextUser));
            return nextUser;
          });
          if (nextUser) return nextUser;
        }
        throw err;
      }
    },
    []
  );

  const loginDemoUser = useCallback(
    (options: {
      isPlatformAdmin?: boolean;
      phone?: string;
      tenantId?: string | null;
    }) => {
      const isPlatformAdmin = Boolean(options.isPlatformAdmin);
      const defaultPhone = isPlatformAdmin
        ? "09120000000"
        : options.tenantId
          ? "09121002030"
          : "09123334455";
      const demoUser = makeDemoUser(
        isPlatformAdmin,
        options.phone || defaultPhone,
        undefined,
        options.tenantId ?? null
      );
      setStoredAccessToken(null);
      setToken(null);
      localStorage.setItem(DEMO_USER_STORAGE_KEY, JSON.stringify(demoUser));
      setUser(demoUser);
      setIsDemoAuth(true);
      if (demoUser.tenant_id) {
        setSubscription(
          DEMO_SUBSCRIPTIONS.find((s) => s.tenant_id === demoUser.tenant_id) ||
            null
        );
      } else {
        setSubscription(null);
      }
    },
    []
  );

  const logout = useCallback(() => {
    setStoredAccessToken(null);
    localStorage.removeItem(DEMO_USER_STORAGE_KEY);
    setToken(null);
    setUser(null);
    setSubscription(null);
    setIsDemoAuth(false);
  }, []);

  const value = useMemo<AuthContextValue>(
    () => ({
      user,
      subscription,
      token,
      loading,
      isAuthenticated: Boolean(user),
      isDemoAuth,
      requestOtp,
      verifyOtp,
      loginWithPassword,
      setPassword,
      updateProfile,
      applySessionUpdate,
      loginDemoUser,
      logout,
      refreshMe,
    }),
    [
      user,
      subscription,
      token,
      loading,
      isDemoAuth,
      requestOtp,
      verifyOtp,
      loginWithPassword,
      setPassword,
      updateProfile,
      applySessionUpdate,
      loginDemoUser,
      logout,
      refreshMe,
    ]
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error("useAuth must be used inside AuthProvider");
  }
  return ctx;
}
