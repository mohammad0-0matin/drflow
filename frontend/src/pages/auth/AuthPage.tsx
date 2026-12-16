import { useState, type FormEvent } from "react";
import {
  CheckCircle2,
  KeyRound,
  LogIn,
  Smartphone,
  Sparkles,
  UserPlus,
} from "lucide-react";
import { useAuth } from "../../context/AuthContext";
import { useTenant } from "../../context/TenantContext";
import { DEMO_TENANTS } from "../../lib/demoData";
import { navigate, useLocation } from "../../lib/router";
import type { AuthUser } from "../../lib/types";
import { Badge } from "../../components/ui/Badge";
import { Button } from "../../components/ui/Button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "../../components/ui/Card";
import { Input } from "../../components/ui/Input";
import { Select } from "../../components/ui/Select";

type AuthMethod = "otp" | "password";

export function AuthPage({ mode }: { mode: "login" | "register" }) {
  const { search } = useLocation();
  const params = new URLSearchParams(search);
  const nextPath = params.get("next") || "";
  const initialRole =
    params.get("role") === "tenant_owner" ? "tenant_owner" : "customer";

  const { requestOtp, verifyOtp, loginWithPassword, loginDemoUser } = useAuth();
  const { tenants, isDemoMode } = useTenant();

  const [authMethod, setAuthMethod] = useState<AuthMethod>("otp");
  const [phone, setPhone] = useState("");
  const [fullName, setFullName] = useState("");
  const [roleChoice, setRoleChoice] = useState<"customer" | "tenant_owner">(
    initialRole
  );
  const [selectedTenantId, setSelectedTenantId] = useState(
    tenants[0]?.id || DEMO_TENANTS[0].id
  );
  const [otpRequested, setOtpRequested] = useState(false);
  const [debugOtp, setDebugOtp] = useState<string | null>(null);
  const [otpCode, setOtpCode] = useState("");
  const [password, setPassword] = useState("");

  const [loading, setLoading] = useState(false);
  const [feedback, setFeedback] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  function redirectAfterAuth(authenticatedUser: AuthUser) {
    if (nextPath && nextPath.startsWith("/")) {
      if (nextPath.startsWith("/admin") && authenticatedUser.role !== "platform_admin") {
        navigate("/");
        return;
      }
      if (
        nextPath.startsWith("/panel") &&
        authenticatedUser.role !== "tenant_owner" &&
        authenticatedUser.role !== "platform_admin"
      ) {
        navigate("/my-bookings");
        return;
      }
      navigate(nextPath);
      return;
    }

    if (authenticatedUser.role === "platform_admin") {
      navigate("/admin");
    } else if (authenticatedUser.role === "tenant_owner") {
      navigate("/panel");
    } else {
      navigate("/my-bookings");
    }
  }

  async function handleRequestOtp(e: FormEvent) {
    e.preventDefault();
    setErrorMsg(null);
    setFeedback(null);
    setLoading(true);
    try {
      const res = await requestOtp(phone);
      setOtpRequested(true);
      setDebugOtp(res.debug_otp);
      setFeedback(res.detail);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "خطا در ارسال کد تایید");
    } finally {
      setLoading(false);
    }
  }

  async function handleVerifyOtp(e: FormEvent) {
    e.preventDefault();
    setErrorMsg(null);
    setFeedback(null);
    setLoading(true);
    try {
      const loggedIn = await verifyOtp({
        phone,
        code: otpCode,
        full_name: fullName.trim() || undefined,
        role: roleChoice,
        tenant_id: roleChoice === "tenant_owner" ? selectedTenantId : null,
      });
      redirectAfterAuth(loggedIn);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "کد تایید نادرست است");
    } finally {
      setLoading(false);
    }
  }

  async function handlePasswordLogin(e: FormEvent) {
    e.preventDefault();
    setErrorMsg(null);
    setFeedback(null);
    setLoading(true);
    try {
      const loggedIn = await loginWithPassword(phone, password);
      redirectAfterAuth(loggedIn);
    } catch (err) {
      setErrorMsg(
        err instanceof Error ? err.message : "شماره تماس یا رمز عبور نادرست است"
      );
    } finally {
      setLoading(false);
    }
  }

  const availableTenants = tenants.length > 0 ? tenants : DEMO_TENANTS;

  return (
    <div className="mx-auto flex max-w-lg flex-col gap-6">
      <div className="text-center">
        <Badge variant="primary" className="mb-2">
          {mode === "register" ? "ثبت‌نام سریع در DrFlow" : "ورود به حساب کاربری"}
        </Badge>
        <h1 className="text-2xl font-extrabold text-foreground">
          {mode === "register"
            ? "ساخت حساب مشتری یا کسب‌وکار"
            : "ورود دوگانه به پلتفرم DrFlow"}
        </h1>
        <p className="mt-1 text-sm text-muted-foreground">
          با شماره موبایل و کد یکبارمصرف (OTP) یا با رمز عبور ثبت‌شده وارد شوید.
        </p>
      </div>

      <Card>
        <CardHeader>
          <div className="flex gap-2">
            <Button
              type="button"
              size="sm"
              className="flex-1"
              variant={authMethod === "otp" ? "primary" : "outline"}
              onClick={() => {
                setAuthMethod("otp");
                setErrorMsg(null);
              }}
            >
              <Smartphone className="h-4 w-4" />
              ورود / ثبت‌نام با OTP
            </Button>
            <Button
              type="button"
              size="sm"
              className="flex-1"
              variant={authMethod === "password" ? "primary" : "outline"}
              onClick={() => {
                setAuthMethod("password");
                setErrorMsg(null);
              }}
            >
              <KeyRound className="h-4 w-4" />
              ورود با رمز عبور
            </Button>
          </div>
        </CardHeader>

        <CardContent className="flex flex-col gap-4">
          {authMethod === "otp" ? (
            <>
              <form onSubmit={handleRequestOtp} className="flex flex-col gap-3">
                <div className="flex flex-col gap-1.5">
                  <label className="text-xs font-semibold text-foreground">
                    شماره موبایل
                  </label>
                  <Input
                    dir="ltr"
                    placeholder="09123456789"
                    value={phone}
                    onChange={(e) => setPhone(e.target.value)}
                    required
                  />
                </div>

                {(mode === "register" || initialRole === "tenant_owner") && (
                  <>
                    <div className="flex flex-col gap-1.5">
                      <label className="text-xs font-semibold text-foreground">
                        نام و نام خانوادگی (برای کاربران جدید)
                      </label>
                      <Input
                        placeholder="مثلاً سارا محمدی"
                        value={fullName}
                        onChange={(e) => setFullName(e.target.value)}
                      />
                    </div>
                    <div className="flex flex-col gap-1.5">
                      <label className="text-xs font-semibold text-foreground">
                        نوع حساب کاربری
                      </label>
                      <Select
                        value={roleChoice}
                        onChange={(e) =>
                          setRoleChoice(
                            e.target.value as "customer" | "tenant_owner"
                          )
                        }
                      >
                        <option value="customer">مشتری / مراجع (رزرو نوبت)</option>
                        <option value="tenant_owner">
                          مالک کسب‌وکار / مدیر کلینیک
                        </option>
                      </Select>
                    </div>
                    {roleChoice === "tenant_owner" && (
                      <div className="flex flex-col gap-1.5">
                        <label className="text-xs font-semibold text-foreground">
                          سازمان / کلینیک متصل
                        </label>
                        <Select
                          value={selectedTenantId}
                          onChange={(e) => setSelectedTenantId(e.target.value)}
                        >
                          {availableTenants.map((t) => (
                            <option key={t.id} value={t.id}>
                              {t.name}
                            </option>
                          ))}
                        </Select>
                      </div>
                    )}
                  </>
                )}

                <Button type="submit" disabled={loading}>
                  <Smartphone className="h-4 w-4" />
                  {loading
                    ? "در حال ارسال کد..."
                    : otpRequested
                      ? "ارسال مجدد کد تایید"
                      : "دریافت کد تایید ۶ رقمی"}
                </Button>
              </form>

              {debugOtp && (
                <div
                  role="status"
                  className="flex flex-col gap-2 rounded-xl border border-primary/40 bg-primary/10 p-4 text-sm"
                >
                  <div className="flex items-center justify-between">
                    <span className="flex items-center gap-1.5 font-bold text-primary">
                      <Sparkles className="h-4 w-4" />
                      کد تایید آزمایشی (Debug OTP):
                    </span>
                    <button
                      type="button"
                      onClick={() => setOtpCode(debugOtp)}
                      className="rounded-md bg-primary px-2.5 py-1 text-xs font-semibold text-primary-foreground transition-opacity hover:opacity-90"
                    >
                      درج خودکار کد
                    </button>
                  </div>
                  <div
                    dir="ltr"
                    className="rounded-lg border border-primary/30 bg-card py-2 text-center font-mono text-2xl font-extrabold tracking-[0.35em] text-foreground"
                  >
                    {debugOtp}
                  </div>
                </div>
              )}

              {otpRequested && (
                <form
                  onSubmit={handleVerifyOtp}
                  className="flex flex-col gap-3 border-t border-border pt-4"
                >
                  <div className="flex flex-col gap-1.5">
                    <label className="text-xs font-semibold text-foreground">
                      کد تایید ۶ رقمی
                    </label>
                    <Input
                      dir="ltr"
                      maxLength={6}
                      placeholder="123456"
                      value={otpCode}
                      onChange={(e) => setOtpCode(e.target.value)}
                      required
                    />
                  </div>
                  <Button type="submit" disabled={loading}>
                    <LogIn className="h-4 w-4" />
                    {loading ? "در حال بررسی..." : "تایید کد و ورود به سامانه"}
                  </Button>
                </form>
              )}
            </>
          ) : (
            <form onSubmit={handlePasswordLogin} className="flex flex-col gap-3">
              <div className="flex flex-col gap-1.5">
                <label className="text-xs font-semibold text-foreground">
                  شماره موبایل
                </label>
                <Input
                  dir="ltr"
                  placeholder="09123456789"
                  value={phone}
                  onChange={(e) => setPhone(e.target.value)}
                  required
                />
              </div>
              <div className="flex flex-col gap-1.5">
                <label className="text-xs font-semibold text-foreground">
                  رمز عبور
                </label>
                <Input
                  type="password"
                  dir="ltr"
                  placeholder="••••••"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  required
                />
              </div>
              <Button type="submit" disabled={loading}>
                <LogIn className="h-4 w-4" />
                {loading ? "در حال ورود..." : "ورود با رمز عبور"}
              </Button>
            </form>
          )}

          {feedback && (
            <div className="flex items-center gap-2 rounded-lg border border-success/30 bg-success/10 px-3 py-2 text-xs text-success">
              <CheckCircle2 className="h-4 w-4 shrink-0" />
              <span>{feedback}</span>
            </div>
          )}

          {errorMsg && (
            <div className="rounded-lg border border-destructive/30 bg-destructive/10 px-3 py-2 text-xs text-destructive">
              {errorMsg}
            </div>
          )}

          <div className="flex items-center justify-between border-t border-border pt-3 text-xs text-muted-foreground">
            <span>
              {mode === "login"
                ? "حساب جدید می‌سازید؟"
                : "قبلاً ثبت‌نام کرده‌اید؟"}
            </span>
            <button
              type="button"
              onClick={() =>
                navigate(
                  mode === "login"
                    ? `/register${search}`
                    : `/login${search}`
                )
              }
              className="flex items-center gap-1 font-semibold text-primary hover:underline"
            >
              <UserPlus className="h-3.5 w-3.5" />
              {mode === "login" ? "ثبت‌نام سریع" : "ورود به حساب"}
            </button>
          </div>
        </CardContent>
      </Card>

      {isDemoMode && (
        <Card>
          <CardHeader>
            <CardTitle className="text-sm">ورود سریع در حالت دمو (آفلاین)</CardTitle>
            <CardDescription>
              برای تست سریع تفکیک ۳ پنل بدون نیاز به سرور بک‌اند، یکی از نقش‌ها را انتخاب کنید:
            </CardDescription>
          </CardHeader>
          <CardContent className="flex flex-wrap gap-2">
            <Button
              size="sm"
              variant="outline"
              onClick={() => {
                loginDemoUser("customer");
                navigate(nextPath || "/my-bookings");
              }}
            >
              ورود دمو: مشتری
            </Button>
            <Button
              size="sm"
              variant="outline"
              onClick={() => {
                loginDemoUser("tenant_owner");
                navigate("/panel");
              }}
            >
              ورود دمو: مالک کسب‌وکار
            </Button>
            <Button
              size="sm"
              variant="outline"
              onClick={() => {
                loginDemoUser("platform_admin");
                navigate("/admin");
              }}
            >
              ورود دمو: ادمین کل
            </Button>
          </CardContent>
        </Card>
      )}
    </div>
  );
}
