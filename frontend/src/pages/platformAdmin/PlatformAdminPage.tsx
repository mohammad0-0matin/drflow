import { useEffect, useState, type FormEvent } from "react";
import {
  Activity,
  Building2,
  CreditCard,
  PauseCircle,
  PlayCircle,
  Plus,
  RefreshCw,
  Server,
  Shield,
} from "lucide-react";
import { useTenant } from "../../context/TenantContext";
import { gatewayApi } from "../../lib/api";
import { DEMO_SERVICES_HEALTH } from "../../lib/demoData";
import {
  formatCurrencyToman,
  formatPersianDateTime,
  formatPersianNumber,
  translateLabel,
} from "../../lib/format";
import { navigate } from "../../lib/router";
import type { ServicesHealthResponse } from "../../lib/types";
import { Badge, statusBadgeVariant } from "../../components/ui/Badge";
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
import { ActivityLogsPage } from "../admin/ActivityLogsPage";

type AdminSection = "tenants" | "health" | "logs";

export function PlatformAdminPage({ currentPath }: { currentPath: string }) {
  const section: AdminSection = currentPath.startsWith("/admin/health")
    ? "health"
    : currentPath.startsWith("/admin/logs")
      ? "logs"
      : "tenants";

  const {
    tenants,
    activeTenantId,
    setActiveTenantId,
    plans,
    subscriptions,
    isDemoMode,
    createTenant,
    createPlan,
    createSubscription,
    activateSubscription,
    suspendSubscription,
  } = useTenant();

  const [health, setHealth] = useState<ServicesHealthResponse | null>(null);
  const [healthLoading, setHealthLoading] = useState(false);

  // Tenant form
  const [tenantName, setTenantName] = useState("");
  const [tenantSlug, setTenantSlug] = useState("");
  const [ownerPhone, setOwnerPhone] = useState("");
  const [businessCategory, setBusinessCategory] = useState("clinic");
  const [requiresPrepayment, setRequiresPrepayment] = useState(false);
  const [prepaymentAmount, setPrepaymentAmount] = useState("0");

  // Plan form
  const [planName, setPlanName] = useState("");
  const [planCode, setPlanCode] = useState("");
  const [planPrice, setPlanPrice] = useState("1500000");
  const [planQuota, setPlanQuota] = useState("2500");

  // Subscription assignment
  const [selectedPlanId, setSelectedPlanId] = useState("");
  const [feedback, setFeedback] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  useEffect(() => {
    if (!selectedPlanId && plans.length > 0) {
      setSelectedPlanId(plans[0].id);
    }
  }, [plans, selectedPlanId]);

  async function loadHealth() {
    setHealthLoading(true);
    setErrorMsg(null);
    if (isDemoMode) {
      setHealth(DEMO_SERVICES_HEALTH);
      setHealthLoading(false);
      return;
    }
    try {
      const res = await gatewayApi.getServicesHealth();
      setHealth(res);
    } catch (err) {
      setErrorMsg(
        err instanceof Error ? err.message : "خطا در دریافت وضعیت سلامت سرویس‌ها"
      );
    } finally {
      setHealthLoading(false);
    }
  }

  useEffect(() => {
    if (section === "health") {
      void loadHealth();
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [section, isDemoMode]);

  async function handleCreateTenant(e: FormEvent) {
    e.preventDefault();
    setFeedback(null);
    setErrorMsg(null);
    try {
      const created = await createTenant({
        name: tenantName.trim(),
        slug: tenantSlug.trim(),
        business_category: businessCategory,
        requires_prepayment: requiresPrepayment,
        prepayment_amount: requiresPrepayment ? prepaymentAmount : "0",
        owner_phone: ownerPhone.trim() || undefined,
      });
      setTenantName("");
      setTenantSlug("");
      setOwnerPhone("");
      setFeedback(`سازمان «${created.name}» با موفقیت ایجاد شد.`);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "خطا در ایجاد سازمان");
    }
  }

  async function handleCreatePlan(e: FormEvent) {
    e.preventDefault();
    setFeedback(null);
    setErrorMsg(null);
    try {
      const created = await createPlan({
        name: planName.trim(),
        code: planCode.trim(),
        monthly_price: planPrice,
        message_quota: Number(planQuota) || 1000,
        max_users: 10,
        max_customers: 2000,
      });
      setPlanName("");
      setPlanCode("");
      setFeedback(`پلن اشتراک «${created.name}» اضافه شد.`);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "خطا در ایجاد پلن");
    }
  }

  async function handleAssignSubscription(e: FormEvent) {
    e.preventDefault();
    if (!selectedPlanId || !activeTenantId) return;
    setFeedback(null);
    setErrorMsg(null);
    try {
      await createSubscription(selectedPlanId, "active");
      setFeedback("اشتراک جدید برای سازمان انتخاب‌شده ثبت و فعال شد.");
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "خطا در تخصیص اشتراک");
    }
  }

  return (
    <div className="flex flex-col gap-6">
      {/* Admin Header & Sub-navigation */}
      <div className="flex flex-col gap-4 rounded-2xl border border-border bg-card p-5 shadow-sm lg:flex-row lg:items-center lg:justify-between">
        <div>
          <div className="flex items-center gap-2">
            <Shield className="h-5 w-5 text-primary" />
            <h1 className="text-xl font-extrabold text-foreground">
              پنل مدیریت کل پلتفرم
            </h1>
            <Badge variant="primary">دسترسی انحصاری مدیریت</Badge>
          </div>
          <p className="mt-1 text-xs text-muted-foreground">
            مدیریت سازمان‌ها و کلینیک‌ها، پلن‌های اشتراک، وضعیت سلامت سامانه و
            گزارش فعالیت‌ها
          </p>
        </div>

        <div className="flex flex-wrap gap-2">
          <Button
            size="sm"
            variant={section === "tenants" ? "primary" : "outline"}
            onClick={() => navigate("/admin")}
          >
            <Building2 className="h-4 w-4" />
            سازمان‌ها و پلن‌ها
          </Button>
          <Button
            size="sm"
            variant={section === "health" ? "primary" : "outline"}
            onClick={() => navigate("/admin/health")}
          >
            <Server className="h-4 w-4" />
            وضعیت سلامت سامانه
          </Button>
          <Button
            size="sm"
            variant={section === "logs" ? "primary" : "outline"}
            onClick={() => navigate("/admin/logs")}
          >
            <Activity className="h-4 w-4" />
            گزارش فعالیت‌ها و رویدادها
          </Button>
        </div>
      </div>

      {feedback && (
        <div className="rounded-lg border border-success/30 bg-success/10 px-4 py-2.5 text-sm text-success">
          {feedback}
        </div>
      )}
      {errorMsg && (
        <div className="rounded-lg border border-destructive/30 bg-destructive/10 px-4 py-2.5 text-sm text-destructive">
          {errorMsg}
        </div>
      )}

      {section === "tenants" && (
        <>
          <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
            {/* Create Tenant */}
            <Card>
              <CardHeader>
                <CardTitle className="flex items-center gap-2">
                  <Plus className="h-4 w-4 text-primary" />
                  تعریف سازمان / کلینیک جدید
                </CardTitle>
                <CardDescription>
                  ثبت سازمان جدید و اتصال آن به شماره موبایل مدیر کلینیک
                </CardDescription>
              </CardHeader>
              <CardContent>
                <form onSubmit={handleCreateTenant} className="flex flex-col gap-3">
                  <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                    <Input
                      placeholder="نام سازمان (مثلاً کلینیک مهر)"
                      value={tenantName}
                      onChange={(e) => setTenantName(e.target.value)}
                      required
                    />
                    <Input
                      dir="ltr"
                      placeholder="نامک انگلیسی (mehr-clinic)"
                      value={tenantSlug}
                      onChange={(e) => setTenantSlug(e.target.value)}
                      required
                    />
                  </div>
                  <Input
                    dir="ltr"
                    placeholder="شماره موبایل مالک/مدیر سازمان (مثلاً 09123456789)"
                    value={ownerPhone}
                    onChange={(e) => setOwnerPhone(e.target.value)}
                  />
                  <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                    <Select
                      value={businessCategory}
                      onChange={(e) => setBusinessCategory(e.target.value)}
                    >
                      <option value="clinic">کلینیک و مطب</option>
                      <option value="dental">دندان‌پزشکی</option>
                      <option value="beauty_salon">کلینیک زیبایی</option>
                    </Select>
                    <Input
                      type="number"
                      min={0}
                      placeholder="مبلغ پیش‌پرداخت (تومان)"
                      value={prepaymentAmount}
                      onChange={(e) => setPrepaymentAmount(e.target.value)}
                      disabled={!requiresPrepayment}
                    />
                  </div>
                  <label className="flex items-center gap-2 text-xs text-foreground">
                    <input
                      type="checkbox"
                      checked={requiresPrepayment}
                      onChange={(e) => setRequiresPrepayment(e.target.checked)}
                    />
                    نیاز به پیش‌پرداخت هنگام رزرو نوبت
                  </label>
                  <Button type="submit" size="sm">
                    ایجاد سازمان جدید
                  </Button>
                </form>
              </CardContent>
            </Card>

            {/* Create Plan */}
            <Card>
              <CardHeader>
                <CardTitle className="flex items-center gap-2">
                  <CreditCard className="h-4 w-4 text-primary" />
                  تعریف پلن اشتراک پلتفرم
                </CardTitle>
                <CardDescription>
                  تعریف پلن‌های اشتراک جدید برای سازمان‌ها و کلینیک‌ها
                </CardDescription>
              </CardHeader>
              <CardContent>
                <form onSubmit={handleCreatePlan} className="flex flex-col gap-3">
                  <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                    <Input
                      placeholder="نام پلن (مثلاً سازمانی ویژه)"
                      value={planName}
                      onChange={(e) => setPlanName(e.target.value)}
                      required
                    />
                    <Input
                      dir="ltr"
                      placeholder="کد پلن (enterprise)"
                      value={planCode}
                      onChange={(e) => setPlanCode(e.target.value)}
                      required
                    />
                  </div>
                  <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                    <Input
                      type="number"
                      min={0}
                      placeholder="قیمت ماهانه (تومان)"
                      value={planPrice}
                      onChange={(e) => setPlanPrice(e.target.value)}
                      required
                    />
                    <Input
                      type="number"
                      min={1}
                      placeholder="سهمیه پیام ماهانه"
                      value={planQuota}
                      onChange={(e) => setPlanQuota(e.target.value)}
                      required
                    />
                  </div>
                  <Button type="submit" size="sm">
                    افزودن پلن جدید
                  </Button>
                </form>
              </CardContent>
            </Card>
          </div>

          {/* All Tenants & Subscriptions Inspection */}
          <Card>
            <CardHeader>
              <CardTitle>فهرست کل سازمان‌های ثبت‌شده و کنترل اشتراک</CardTitle>
              <CardDescription>
                انتخاب هر سازمان برای مشاهده، فعال‌سازی یا تعلیق وضعیت اشتراک
              </CardDescription>
            </CardHeader>
            <CardContent className="flex flex-col gap-4">
              <div className="w-full overflow-x-auto">
                <table className="w-full text-right text-sm">
                  <thead>
                    <tr className="border-b border-border text-xs text-muted-foreground">
                      <th className="py-2">نام سازمان</th>
                      <th className="py-2">دسته‌بندی</th>
                      <th className="py-2">پیش‌پرداخت</th>
                      <th className="py-2">شناسه سازمان</th>
                      <th className="py-2">عملیات</th>
                    </tr>
                  </thead>
                  <tbody>
                    {tenants.map((t) => (
                      <tr key={t.id} className="border-b border-border/60">
                        <td className="py-2.5 font-semibold text-foreground">
                          {t.name}
                        </td>
                        <td className="py-2.5 text-xs text-muted-foreground">
                          {translateLabel(t.business_category || "clinic")}
                        </td>
                        <td className="py-2.5 text-xs">
                          {t.requires_prepayment ? (
                            <Badge variant="primary">
                              {formatCurrencyToman(t.prepayment_amount || "0")}
                            </Badge>
                          ) : (
                            <Badge variant="muted">ندارد</Badge>
                          )}
                        </td>
                        <td className="py-2.5 font-mono text-xs text-muted-foreground">
                          {t.id.slice(0, 8)}...
                        </td>
                        <td className="py-2.5">
                          <Button
                            size="sm"
                            variant={activeTenantId === t.id ? "primary" : "outline"}
                            onClick={() => setActiveTenantId(t.id)}
                          >
                            {activeTenantId === t.id ? "انتخاب‌شده" : "مدیریت اشتراک"}
                          </Button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              {/* Active Tenant Subscription Control */}
              <div className="rounded-xl border border-border bg-muted/30 p-4">
                <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
                  <span className="text-sm font-bold text-foreground">
                    اشتراک‌های سازمان انتخاب‌شده
                  </span>
                  <form
                    onSubmit={handleAssignSubscription}
                    className="flex flex-wrap items-center gap-2"
                  >
                    <div className="w-52">
                      <Select
                        value={selectedPlanId}
                        onChange={(e) => setSelectedPlanId(e.target.value)}
                      >
                        {plans.map((p) => (
                          <option key={p.id} value={p.id}>
                            {p.name} ({formatCurrencyToman(p.monthly_price)})
                          </option>
                        ))}
                      </Select>
                    </div>
                    <Button type="submit" size="sm">
                      تخصیص اشتراک فعال
                    </Button>
                  </form>
                </div>

                {subscriptions.length === 0 ? (
                  <p className="text-xs text-muted-foreground">
                    اشتراکی برای این سازمان ثبت نشده است.
                  </p>
                ) : (
                  <div className="flex flex-col gap-2">
                    {subscriptions.map((sub) => (
                      <div
                        key={sub.id}
                        className="flex flex-col justify-between gap-2 rounded-lg border border-border bg-card p-3 sm:flex-row sm:items-center"
                      >
                        <div className="flex flex-wrap items-center gap-2 text-xs">
                          <span className="font-bold text-foreground">
                            {sub.plan_detail?.name || "پلن اشتراک"}
                          </span>
                          <Badge variant={statusBadgeVariant(sub.status)}>
                            {translateLabel(sub.status)}
                          </Badge>
                          <span className="text-muted-foreground">
                            مصرف سهمیه: {formatPersianNumber(sub.used_quota)} /{" "}
                            {formatPersianNumber(
                              sub.plan_detail?.message_quota ?? 0
                            )}
                          </span>
                          <span className="text-muted-foreground">
                            انقضا: {formatPersianDateTime(sub.ends_at)}
                          </span>
                        </div>
                        <div className="flex gap-2">
                          <Button
                            size="sm"
                            variant="outline"
                            onClick={() => void activateSubscription(sub.id)}
                          >
                            <PlayCircle className="h-3.5 w-3.5" />
                            فعال‌سازی
                          </Button>
                          <Button
                            size="sm"
                            variant="destructive"
                            onClick={() => void suspendSubscription(sub.id)}
                          >
                            <PauseCircle className="h-3.5 w-3.5" />
                            تعلیق
                          </Button>
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </CardContent>
          </Card>
        </>
      )}

      {section === "health" && (
        <Card>
          <CardHeader className="flex flex-row items-center justify-between gap-2">
            <div>
              <CardTitle className="flex items-center gap-2">
                <Server className="h-5 w-5 text-primary" />
                وضعیت سلامت سرویس‌های سامانه
              </CardTitle>
              <CardDescription>
                پایش لحظه‌ای وضعیت بخش‌های مختلف سامانه (صرفاً قابل مشاهده برای
                مدیر کل)
              </CardDescription>
            </div>
            <Button
              size="sm"
              variant="outline"
              onClick={() => void loadHealth()}
              disabled={healthLoading}
            >
              <RefreshCw
                className={`h-4 w-4 ${healthLoading ? "animate-spin" : ""}`}
              />
              بررسی مجدد
            </Button>
          </CardHeader>
          <CardContent>
            <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
              {Object.entries(health?.services || {}).map(([name, info]) => (
                <div
                  key={name}
                  className="flex items-center justify-between rounded-xl border border-border bg-muted/40 p-4"
                >
                  <div>
                    <p className="font-mono text-xs font-bold text-foreground">
                      {name}
                    </p>
                    <p className="mt-1 text-xs text-muted-foreground">
                      HTTP Status: {info.http_status}
                    </p>
                    {info.error && (
                      <p className="mt-1 text-xs text-destructive">{info.error}</p>
                    )}
                  </div>
                  <Badge variant={statusBadgeVariant(info.status)}>
                    {info.status === "ok"
                      ? "سالم"
                      : info.status === "demo"
                        ? "حالت دمو"
                        : "دسترس‌ناپذیر"}
                  </Badge>
                </div>
              ))}
            </div>
          </CardContent>
        </Card>
      )}

      {section === "logs" && <ActivityLogsPage />}
    </div>
  );
}
