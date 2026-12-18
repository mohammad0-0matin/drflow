import { useCallback, useEffect, useState, type FormEvent } from "react";
import {
  Bell,
  Briefcase,
  Building2,
  CalendarClock,
  CheckCircle2,
  ClipboardCheck,
  Coins,
  CreditCard,
  LayoutDashboard,
  Megaphone,
  Plus,
  Settings,
  TrendingUp,
} from "lucide-react";
import { useAuth } from "../../context/AuthContext";
import { useTenant } from "../../context/TenantContext";
import { gatewayApi } from "../../lib/api";
import { DEMO_APPOINTMENTS, DEMO_ROI, DEMO_SERVICES } from "../../lib/demoData";
import {
  formatCurrencyToman,
  formatPersianDateTime,
  formatPersianNumber,
  translateLabel,
} from "../../lib/format";
import { navigate } from "../../lib/router";
import type { Appointment, ROIMetrics, ServiceItem, SubscriptionPlan } from "../../lib/types";
import { WeeklyAppointmentsView } from "../../components/appointments/WeeklyAppointmentsView";
import { BroadcastCampaignsTab } from "../../components/campaigns/BroadcastCampaignsTab";
import { FakePaymentModal } from "../../components/payments/FakePaymentModal";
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
import { DashboardSkeleton } from "../../components/ui/Skeleton";
import { NotificationsPage } from "../admin/NotificationsPage";
import { RetentionPage } from "../admin/RetentionPage";

type PanelTab =
  | "overview"
  | "appointments"
  | "services"
  | "retention"
  | "campaigns"
  | "notifications";

export function TenantPanelPage({ currentPath }: { currentPath: string }) {
  const activeTab: PanelTab = currentPath.startsWith("/panel/appointments")
    ? "appointments"
    : currentPath.startsWith("/panel/services")
      ? "services"
      : currentPath.startsWith("/panel/retention")
        ? "retention"
        : currentPath.startsWith("/panel/campaigns")
          ? "campaigns"
          : currentPath.startsWith("/panel/notifications")
            ? "notifications"
            : "overview";

  const { user, refreshMe } = useAuth();
  const {
    tenants,
    activeTenantId,
    activeTenant,
    setActiveTenantId,
    plans,
    activeSubscription,
    isDemoMode,
    createTenant,
    updateTenantSettings,
    applySubscriptionUpdate,
    refreshTenantData,
  } = useTenant();

  const [roi, setRoi] = useState<ROIMetrics | null>(null);
  const [appointments, setAppointments] = useState<Appointment[]>([]);
  const [services, setServices] = useState<ServiceItem[]>([]);
  const [statusFilter, setStatusFilter] = useState<string>("");
  const [loading, setLoading] = useState(false);
  const [feedback, setFeedback] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  // Onboarding form when user has no clinic yet (!user.tenant_id)
  const [newClinicName, setNewClinicName] = useState("");
  const [newClinicSlug, setNewClinicSlug] = useState("");
  const [newClinicCategory, setNewClinicCategory] = useState("clinic");
  const [newClinicPrepay, setNewClinicPrepay] = useState(false);
  const [newClinicPrepayAmount, setNewClinicPrepayAmount] = useState("0");
  const [creatingClinic, setCreatingClinic] = useState(false);
  const [showCreateClinicForm, setShowCreateClinicForm] = useState(false);

  // Payment modal state for subscription renewal/purchase
  const [payingPlan, setPayingPlan] = useState<SubscriptionPlan | null>(null);

  // Prepayment / business settings state
  const [bizCategory, setBizCategory] = useState("clinic");
  const [reqPrepay, setReqPrepay] = useState(false);
  const [prepayAmount, setPrepayAmount] = useState("0");

  // Service creation form
  const [srvTitle, setSrvTitle] = useState("");
  const [srvDuration, setSrvDuration] = useState("");
  const [srvPrice, setSrvPrice] = useState("");
  const [srvFollowupDays, setSrvFollowupDays] = useState("");

  useEffect(() => {
    if (activeTenant) {
      setBizCategory(activeTenant.business_category || "clinic");
      setReqPrepay(Boolean(activeTenant.requires_prepayment));
      setPrepayAmount(activeTenant.prepayment_amount || "0");
    }
  }, [activeTenant]);

  const loadOverview = useCallback(async () => {
    if (!activeTenantId) return;
    setLoading(true);
    setErrorMsg(null);
    if (isDemoMode) {
      setRoi(
        DEMO_ROI[activeTenantId] || {
          tenant_id: activeTenantId,
          total_schedules: 0,
          status_breakdown: {},
          converted_count: 0,
          conversion_rate_percent: 0,
          total_revenue: "0",
          total_cost: "0",
          net_profit: "0",
          roi_percent: 0,
        }
      );
      setLoading(false);
      return;
    }
    try {
      const data = await gatewayApi.getRoiAnalytics(activeTenantId);
      setRoi(data);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "خطا در دریافت گزارش بازگشت");
    } finally {
      setLoading(false);
    }
  }, [activeTenantId, isDemoMode]);

  const loadAppointments = useCallback(async () => {
    if (!activeTenantId) return;
    setLoading(true);
    setErrorMsg(null);
    if (isDemoMode) {
      const list = DEMO_APPOINTMENTS.filter(
        (a) =>
          a.tenant_id === activeTenantId &&
          (!statusFilter || a.status === statusFilter)
      );
      setAppointments(list);
      setLoading(false);
      return;
    }
    try {
      const list = await gatewayApi.listAppointments(
        activeTenantId,
        statusFilter || undefined
      );
      setAppointments(list);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "خطا در دریافت لیست نوبت‌ها");
    } finally {
      setLoading(false);
    }
  }, [activeTenantId, isDemoMode, statusFilter]);

  const loadServices = useCallback(async () => {
    if (!activeTenantId) return;
    setLoading(true);
    setErrorMsg(null);
    if (isDemoMode) {
      setServices(DEMO_SERVICES.filter((s) => s.tenant_id === activeTenantId));
      setLoading(false);
      return;
    }
    try {
      const list = await gatewayApi.listServices(activeTenantId);
      setServices(list);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "خطا در دریافت خدمات");
    } finally {
      setLoading(false);
    }
  }, [activeTenantId, isDemoMode]);

  useEffect(() => {
    setFeedback(null);
    setErrorMsg(null);
    if (activeTab === "overview") void loadOverview();
    if (activeTab === "appointments") {
      void loadAppointments();
      void loadServices();
    }
    if (activeTab === "services") void loadServices();
  }, [activeTab, loadOverview, loadAppointments, loadServices]);

  async function handleUpdateAppointmentStatus(
    appointmentId: string,
    newStatus: "completed" | "no_show" | "cancelled"
  ) {
    setFeedback(null);
    setErrorMsg(null);
    try {
      if (isDemoMode) {
        setAppointments((prev) =>
          prev.map((a) => (a.id === appointmentId ? { ...a, status: newStatus } : a))
        );
        setFeedback(
          newStatus === "completed"
            ? "نوبت تکمیل شد و یادآور پیگیری دوره‌ای در حالت دمو ساخته شد."
            : newStatus === "no_show"
              ? "عدم حضور ثبت شد و یادآور فوری با کد تخفیف COMEBACK ارسال گردید."
              : "نوبت لغو شد."
        );
        return;
      }

      const res = await gatewayApi.updateAppointmentStatus(
        activeTenantId,
        appointmentId,
        { status: newStatus }
      );
      setAppointments((prev) =>
        prev.map((a) => (a.id === appointmentId ? res.appointment : a))
      );
      if (res.followup_schedule) {
        const extra = res.followup_schedule.discount_code
          ? ` با کد تخفیف ${res.followup_schedule.discount_code}`
          : ` (کد پیگیری: ${res.followup_schedule.token_code})`;
        setFeedback(
          `وضعیت نوبت به «${translateLabel(newStatus)}» تغییر یافت و یادآور${extra} ایجاد شد.`
        );
      } else {
        setFeedback(`وضعیت نوبت به «${translateLabel(newStatus)}» تغییر یافت.`);
      }
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "خطا در تغییر وضعیت نوبت");
    }
  }

  async function handleSaveBusinessSettings(e: FormEvent) {
    e.preventDefault();
    if (!activeTenantId) return;
    setFeedback(null);
    setErrorMsg(null);
    try {
      await updateTenantSettings(activeTenantId, {
        business_category: bizCategory,
        requires_prepayment: reqPrepay,
        prepayment_amount: reqPrepay ? prepayAmount || "0" : "0",
      });
      setFeedback("تنظیمات کسب‌وکار و پیش‌پرداخت با موفقیت ذخیره شد.");
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "خطا در ذخیره تنظیمات");
    }
  }

  async function handleCreateService(e: FormEvent) {
    e.preventDefault();
    if (!activeTenantId) return;
    setFeedback(null);
    setErrorMsg(null);
    try {
      if (isDemoMode) {
        const created: ServiceItem = {
          id: `srv-${Date.now()}`,
          tenant_id: activeTenantId,
          title: srvTitle.trim(),
          duration_minutes: Number(srvDuration) || 30,
          price: srvPrice || "0",
          default_followup_days: Number(srvFollowupDays) || 30,
          is_active: true,
          created_at: new Date().toISOString(),
          updated_at: new Date().toISOString(),
        };
        setServices((prev) => [created, ...prev]);
      } else {
        const created = await gatewayApi.createService(activeTenantId, {
          title: srvTitle.trim(),
          duration_minutes: Number(srvDuration) || 30,
          price: srvPrice || "0",
          default_followup_days: Number(srvFollowupDays) || 30,
          is_active: true,
        });
        setServices((prev) => [created, ...prev]);
      }
      setSrvTitle("");
      setSrvDuration("");
      setSrvPrice("");
      setSrvFollowupDays("");
      setFeedback("خدمت جدید با موفقیت اضافه شد.");
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "خطا در افزودن خدمت");
    }
  }

  async function handleToggleServiceActive(srv: ServiceItem) {
    setFeedback(null);
    setErrorMsg(null);
    try {
      if (isDemoMode) {
        setServices((prev) =>
          prev.map((s) => (s.id === srv.id ? { ...s, is_active: !s.is_active } : s))
        );
        return;
      }
      const updated = await gatewayApi.updateService(activeTenantId, srv.id, {
        is_active: !srv.is_active,
      });
      setServices((prev) => prev.map((s) => (s.id === srv.id ? updated : s)));
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "خطا در تغییر وضعیت خدمت");
    }
  }

  async function handleCreateMyClinic(e: FormEvent) {
    e.preventDefault();
    setFeedback(null);
    setErrorMsg(null);
    setCreatingClinic(true);
    try {
      const created = await createTenant({
        name: newClinicName.trim(),
        slug: newClinicSlug.trim(),
        business_category: newClinicCategory,
        requires_prepayment: newClinicPrepay,
        prepayment_amount: newClinicPrepay ? newClinicPrepayAmount || "0" : "0",
      });
      setNewClinicName("");
      setNewClinicSlug("");
      setShowCreateClinicForm(false);
      setFeedback(`کلینیک «${created.name}» با موفقیت ثبت شد.`);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "خطا در ثبت کلینیک جدید");
    } finally {
      setCreatingClinic(false);
    }
  }

  if (!user?.tenant_id && !user?.is_platform_admin) {
    return (
      <div className="mx-auto flex max-w-xl flex-col gap-6 py-4">
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-lg">
              <Building2 className="h-5 w-5 text-primary" />
              ثبت کلینیک جدید
            </CardTitle>
            <CardDescription>
              شما هنوز کلینیک یا کسب‌وکاری ثبت نکرده‌اید. با تکمیل مشخصات زیر،
              کلینیک اختصاصی خود را بسازید و بلافاصله وارد پنل مدیریت آن شوید.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <form onSubmit={handleCreateMyClinic} className="flex flex-col gap-4">
              <div className="flex flex-col gap-1.5">
                <label className="text-xs font-semibold text-foreground">
                  نام کلینیک / مرکز
                </label>
                <Input
                  placeholder="مثلاً کلینیک تخصصی مهر"
                  value={newClinicName}
                  onChange={(e) => setNewClinicName(e.target.value)}
                  required
                />
              </div>

              <div className="flex flex-col gap-1.5">
                <label className="text-xs font-semibold text-foreground">
                  شناسه یکتا (انگلیسی)
                </label>
                <Input
                  dir="ltr"
                  placeholder="mehr-clinic"
                  value={newClinicSlug}
                  onChange={(e) => setNewClinicSlug(e.target.value)}
                  required
                />
              </div>

              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                <div className="flex flex-col gap-1.5">
                  <label className="text-xs font-semibold text-foreground">
                    دسته‌بندی کسب‌وکار
                  </label>
                  <Select
                    value={newClinicCategory}
                    onChange={(e) => setNewClinicCategory(e.target.value)}
                  >
                    <option value="clinic">کلینیک و مطب</option>
                    <option value="dental">دندان‌پزشکی</option>
                    <option value="beauty_salon">کلینیک زیبایی</option>
                  </Select>
                </div>
                <div className="flex flex-col gap-1.5">
                  <label className="text-xs font-semibold text-foreground">
                    مبلغ پیش‌پرداخت (تومان)
                  </label>
                  <Input
                    type="number"
                    min={0}
                    value={newClinicPrepayAmount}
                    onChange={(e) => setNewClinicPrepayAmount(e.target.value)}
                    disabled={!newClinicPrepay}
                  />
                </div>
              </div>

              <label className="flex items-center gap-2 rounded-lg border border-border bg-muted/40 p-3 text-xs font-medium text-foreground">
                <input
                  type="checkbox"
                  checked={newClinicPrepay}
                  onChange={(e) => setNewClinicPrepay(e.target.checked)}
                />
                دریافت پیش‌پرداخت آنلاین هنگام رزرو نوبت مشتریان
              </label>

              {errorMsg && (
                <div className="rounded-lg border border-destructive/30 bg-destructive/10 px-3 py-2 text-xs text-destructive">
                  {errorMsg}
                </div>
              )}

              <Button type="submit" disabled={creatingClinic}>
                <Plus className="h-4 w-4" />
                {creatingClinic
                  ? "در حال ثبت کلینیک..."
                  : "ثبت و ورود به پنل کلینیک"}
              </Button>
            </form>
          </CardContent>
        </Card>
      </div>
    );
  }

  const quotaTotal =
    activeSubscription?.total_quota ??
    (activeSubscription
      ? activeSubscription.used_quota + activeSubscription.remaining_quota
      : 0);
  const quotaUsed = activeSubscription?.used_quota ?? 0;
  const quotaPercent = Math.min(
    100,
    Math.round((quotaUsed / Math.max(1, quotaTotal)) * 100)
  );

  return (
    <div className="flex flex-col gap-6">
      {/* Business Panel Header & Navigation */}
      <div className="flex flex-col gap-4 rounded-2xl border border-border bg-card p-5 shadow-sm">
        <div className="flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <Building2 className="h-5 w-5 text-primary" />
              <h1 className="text-xl font-extrabold text-foreground">
                پنل مدیریت کسب‌وکار: {activeTenant?.name || "کلینیک من"}
              </h1>
              {activeSubscription && (
                <Badge variant={statusBadgeVariant(activeSubscription.status)}>
                  اشتراک: {translateLabel(activeSubscription.status)}
                </Badge>
              )}
            </div>
            <p className="mt-1 text-xs text-muted-foreground">
              مدیریت نوبت‌ها، خدمات، تنظیمات پیش‌پرداخت، تمدید اشتراک و پیگیری مراجعین
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2" data-tour="panel-clinic-selector">
            {tenants.length > 0 && (
              <div className="flex items-center gap-2">
                <span className="text-xs text-muted-foreground">کلینیک فعال:</span>
                <div className="w-48">
                  <Select
                    value={activeTenantId}
                    onChange={(e) => setActiveTenantId(e.target.value)}
                  >
                    {tenants.map((t) => (
                      <option key={t.id} value={t.id}>
                        {t.name}
                      </option>
                    ))}
                  </Select>
                </div>
              </div>
            )}
            <Button
              size="sm"
              variant="outline"
              onClick={() => setShowCreateClinicForm((v) => !v)}
            >
              <Plus className="h-4 w-4" />
              ثبت کلینیک جدید
            </Button>
          </div>
        </div>

        {showCreateClinicForm && (
          <form
            onSubmit={handleCreateMyClinic}
            className="grid grid-cols-1 gap-3 rounded-xl border border-border bg-muted/40 p-4 md:grid-cols-3"
          >
            <Input
              placeholder="نام کلینیک جدید"
              value={newClinicName}
              onChange={(e) => setNewClinicName(e.target.value)}
              required
            />
            <Input
              dir="ltr"
              placeholder="slug-clinic"
              value={newClinicSlug}
              onChange={(e) => setNewClinicSlug(e.target.value)}
              required
            />
            <div className="flex items-center gap-2">
              <Button type="submit" size="sm" disabled={creatingClinic}>
                {creatingClinic ? "در حال ثبت..." : "ایجاد کلینیک"}
              </Button>
              <Button
                type="button"
                size="sm"
                variant="ghost"
                onClick={() => setShowCreateClinicForm(false)}
              >
                انصراف
              </Button>
            </div>
          </form>
        )}

        <div className="flex flex-wrap gap-2 border-t border-border pt-3">
          <Button
            size="sm"
            variant={activeTab === "overview" ? "primary" : "outline"}
            onClick={() => navigate("/panel")}
            data-tour="panel-tab-overview"
          >
            <LayoutDashboard className="h-4 w-4" />
            داشبورد و اشتراک
          </Button>
          <Button
            size="sm"
            variant={activeTab === "appointments" ? "primary" : "outline"}
            onClick={() => navigate("/panel/appointments")}
            data-tour="panel-tab-appointments"
          >
            <ClipboardCheck className="h-4 w-4" />
            نوبت‌های رزروشده
          </Button>
          <Button
            size="sm"
            variant={activeTab === "services" ? "primary" : "outline"}
            onClick={() => navigate("/panel/services")}
            data-tour="panel-tab-services"
          >
            <Settings className="h-4 w-4" />
            خدمات و پیش‌پرداخت
          </Button>
          <Button
            size="sm"
            variant={activeTab === "retention" ? "primary" : "outline"}
            onClick={() => navigate("/panel/retention")}
            data-tour="panel-tab-retention"
          >
            <CalendarClock className="h-4 w-4" />
            مشتریان و یادآورها
          </Button>
          <Button
            size="sm"
            variant={activeTab === "campaigns" ? "primary" : "outline"}
            onClick={() => navigate("/panel/campaigns")}
            data-tour="panel-tab-campaigns"
          >
            <Megaphone className="h-4 w-4" />
            کمپین‌های تخفیف
          </Button>
          <Button
            size="sm"
            variant={activeTab === "notifications" ? "primary" : "outline"}
            onClick={() => navigate("/panel/notifications")}
            data-tour="panel-tab-notifications"
          >
            <Bell className="h-4 w-4" />
            اعلان‌های سازمان
          </Button>
        </div>
      </div>

      {feedback && (
        <div className="flex items-center gap-2 rounded-lg border border-success/30 bg-success/10 px-4 py-2.5 text-sm text-success">
          <CheckCircle2 className="h-4 w-4 shrink-0" />
          <span>{feedback}</span>
        </div>
      )}
      {errorMsg && (
        <div className="rounded-lg border border-destructive/30 bg-destructive/10 px-4 py-2.5 text-sm text-destructive">
          {errorMsg}
        </div>
      )}

      {/* TAB 1: Overview, ROI & Subscription Renewal */}
      {activeTab === "overview" && (
        <>
          {loading ? (
            <DashboardSkeleton />
          ) : (
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
              <Card>
                <CardHeader className="pb-2">
                  <CardDescription>نرخ بازگشت مراجعین</CardDescription>
                  <CardTitle className="flex items-center justify-between text-2xl font-extrabold">
                    <span>{formatPersianNumber(roi?.conversion_rate_percent ?? 0)}٪</span>
                    <TrendingUp className="h-5 w-5 text-primary" />
                  </CardTitle>
                </CardHeader>
                <CardContent className="text-xs text-muted-foreground">
                  {formatPersianNumber(roi?.converted_count ?? 0)} بازگشت از{" "}
                  {formatPersianNumber(roi?.total_schedules ?? 0)} پیگیری
                </CardContent>
              </Card>

              <Card>
                <CardHeader className="pb-2">
                  <CardDescription>سود خالص بازگشتی</CardDescription>
                  <CardTitle className="flex items-center justify-between text-xl font-extrabold text-success">
                    <span>{formatCurrencyToman(roi?.net_profit ?? 0)}</span>
                    <Coins className="h-5 w-5 text-success" />
                  </CardTitle>
                </CardHeader>
                <CardContent className="text-xs text-muted-foreground">
                  نرخ بازگشت مراجعین: {formatPersianNumber(roi?.roi_percent ?? 0)}٪
                </CardContent>
              </Card>

              <Card data-tour="panel-main-action">
                <CardHeader className="pb-2">
                  <CardDescription>وضعیت اشتراک فعلی</CardDescription>
                  <CardTitle className="text-lg font-bold">
                    {activeSubscription?.plan_detail?.name || "فاقد اشتراک فعال"}
                  </CardTitle>
                </CardHeader>
                <CardContent className="flex items-center justify-between text-xs">
                  <Badge
                    variant={statusBadgeVariant(
                      activeSubscription?.status || "expired"
                    )}
                  >
                    {translateLabel(activeSubscription?.status || "expired")}
                  </Badge>
                  <span className="text-muted-foreground">
                    انقضا: {formatPersianDateTime(activeSubscription?.ends_at)}
                  </span>
                </CardContent>
              </Card>

              <Card>
                <CardHeader className="pb-2">
                  <CardDescription>مصرف سهمیه پیام</CardDescription>
                  <CardTitle className="text-lg font-bold">
                    {formatPersianNumber(quotaUsed)} /{" "}
                    {formatPersianNumber(quotaTotal)}
                  </CardTitle>
                </CardHeader>
                <CardContent className="flex flex-col gap-2">
                  <div className="h-2 w-full overflow-hidden rounded-full bg-muted">
                    <div
                      className="h-full bg-primary transition-all duration-300"
                      style={{ width: `${quotaPercent}%` }}
                    />
                  </div>
                  <span className="text-xs text-muted-foreground">
                    {formatPersianNumber(quotaPercent)}٪ مصرف‌شده
                  </span>
                </CardContent>
              </Card>
            </div>
          )}

          {/* Purchase / Renew Subscription via Fake Payment Gateway */}
          <Card>
            <CardHeader>
              <CardTitle className="flex items-center gap-2">
                <CreditCard className="h-4 w-4 text-primary" />
                خرید یا تمدید اشتراک سازمان
              </CardTitle>
              <CardDescription>
                بلافاصله پس از پرداخت موفق، اشتراک کلینیک شما فعال می‌شود.
              </CardDescription>
            </CardHeader>
            <CardContent>
              <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
                {plans.map((plan) => (
                  <div
                    key={plan.id}
                    className="flex flex-col justify-between gap-3 rounded-xl border border-border bg-muted/30 p-4"
                  >
                    <div>
                      <div className="flex items-center justify-between">
                        <h3 className="font-bold text-foreground">{plan.name}</h3>
                        <Badge variant="primary">
                          {formatCurrencyToman(plan.monthly_price)}
                        </Badge>
                      </div>
                      <p className="mt-2 text-xs text-muted-foreground">
                        سهمیه پیام ماهانه: {formatPersianNumber(plan.message_quota)} •
                        حداکثر کاربر: {formatPersianNumber(plan.max_users)}
                      </p>
                    </div>
                    <Button
                      size="sm"
                      onClick={() => setPayingPlan(plan)}
                    >
                      <CreditCard className="h-4 w-4" />
                      خرید / تمدید این پلن
                    </Button>
                  </div>
                ))}
              </div>
            </CardContent>
          </Card>
        </>
      )}

      {/* TAB 2: Appointments Management (Weekly Grid + List + Manual Create) */}
      {activeTab === "appointments" && (
        <WeeklyAppointmentsView
          tenantId={activeTenantId}
          appointments={appointments}
          services={services}
          statusFilter={statusFilter}
          isDemoMode={isDemoMode}
          onChangeStatusFilter={setStatusFilter}
          onRefresh={loadAppointments}
          onAppointmentCreated={(created) =>
            setAppointments((prev) => [created, ...prev])
          }
          onUpdateStatus={handleUpdateAppointmentStatus}
          onError={(msg) => setErrorMsg(msg)}
          onFeedback={(msg) => setFeedback(msg)}
        />
      )}

      {/* TAB 3: Services & Prepayment Settings */}
      {activeTab === "services" && (
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
          {/* Prepayment Settings */}
          <Card>
            <CardHeader>
              <CardTitle className="flex items-center gap-2">
                <Settings className="h-4 w-4 text-primary" />
                تنظیمات کسب‌وکار و پیش‌پرداخت نوبت
              </CardTitle>
              <CardDescription>
                تعیین کنید آیا مشتریان هنگام رزرو نوبت باید مبلغ پیش‌پرداخت را از
                طریق درگاه پرداخت کنند یا خیر
              </CardDescription>
            </CardHeader>
            <CardContent>
              <form
                onSubmit={handleSaveBusinessSettings}
                className="flex flex-col gap-3"
              >
                <div className="flex flex-col gap-1.5">
                  <label className="text-xs font-semibold text-foreground">
                    دسته‌بندی کسب‌وکار
                  </label>
                  <Select
                    value={bizCategory}
                    onChange={(e) => setBizCategory(e.target.value)}
                  >
                    <option value="clinic">کلینیک و مطب</option>
                    <option value="dental">دندان‌پزشکی</option>
                    <option value="beauty_salon">کلینیک زیبایی</option>
                  </Select>
                </div>

                <label className="flex items-center gap-2 rounded-lg border border-border bg-muted/40 p-3 text-sm font-medium text-foreground">
                  <input
                    type="checkbox"
                    checked={reqPrepay}
                    onChange={(e) => setReqPrepay(e.target.checked)}
                  />
                  الزام پیش‌پرداخت آنلاین هنگام رزرو نوبت
                </label>

                <div className="flex flex-col gap-1.5">
                  <label className="text-xs font-semibold text-foreground">
                    مبلغ پیش‌پرداخت (تومان)
                  </label>
                  <Input
                    type="number"
                    min={0}
                    value={prepayAmount}
                    onChange={(e) => setPrepayAmount(e.target.value)}
                    disabled={!reqPrepay}
                  />
                </div>

                <Button type="submit" size="sm">
                  ذخیره تنظیمات کسب‌وکار
                </Button>
              </form>
            </CardContent>
          </Card>

          {/* Create Service */}
          <Card>
            <CardHeader>
              <CardTitle className="flex items-center gap-2">
                <Plus className="h-4 w-4 text-primary" />
                افزودن خدمت قابل رزرو
              </CardTitle>
              <CardDescription>
                بازه یادآور پیش‌فرض پس از تکمیل هر نوبت به‌صورت خودکار اعمال می‌شود
              </CardDescription>
            </CardHeader>
            <CardContent>
              <form onSubmit={handleCreateService} className="flex flex-col gap-3">
                <Input
                  placeholder="عنوان خدمت (مثلاً مزوتراپی مو)"
                  value={srvTitle}
                  onChange={(e) => setSrvTitle(e.target.value)}
                  required
                />
                <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
                  <Input
                    type="number"
                    min={5}
                    placeholder="مدت (دقیقه)"
                    value={srvDuration}
                    onChange={(e) => setSrvDuration(e.target.value)}
                    required
                  />
                  <Input
                    type="number"
                    min={0}
                    placeholder="تعرفه (تومان)"
                    value={srvPrice}
                    onChange={(e) => setSrvPrice(e.target.value)}
                    required
                  />
                  <Input
                    type="number"
                    min={1}
                    placeholder="یادآور بعد از (روز)"
                    value={srvFollowupDays}
                    onChange={(e) => setSrvFollowupDays(e.target.value)}
                    required
                  />
                </div>
                <Button type="submit" size="sm">
                  ثبت خدمت جدید
                </Button>
              </form>
            </CardContent>
          </Card>

          {/* Services List */}
          <Card className="lg:col-span-2">
            <CardHeader>
              <CardTitle className="flex items-center gap-2">
                <Briefcase className="h-4 w-4 text-primary" />
                لیست خدمات سازمان
              </CardTitle>
            </CardHeader>
            <CardContent>
              <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
                {services.length === 0 ? (
                  <p className="text-xs text-muted-foreground">
                    خدمتی برای این سازمان تعریف نشده است.
                  </p>
                ) : (
                  services.map((srv) => (
                    <div
                      key={srv.id}
                      className="flex items-center justify-between gap-3 rounded-xl border border-border bg-muted/30 p-4"
                    >
                      <div>
                        <p className="font-bold text-foreground">{srv.title}</p>
                        <p className="mt-1 text-xs text-muted-foreground">
                          تعرفه: {formatCurrencyToman(srv.price)} • مدت:{" "}
                          {formatPersianNumber(srv.duration_minutes)} دقیقه •
                          یادآور خودکار: +{formatPersianNumber(srv.default_followup_days)}{" "}
                          روز
                        </p>
                      </div>
                      <div className="flex shrink-0 items-center gap-2">
                        <span
                          className={`text-xs font-medium ${
                            srv.is_active
                              ? "text-success"
                              : "text-muted-foreground"
                          }`}
                        >
                          {srv.is_active ? "فعال" : "غیرفعال"}
                        </span>
                        <button
                          type="button"
                          role="switch"
                          aria-checked={srv.is_active}
                          aria-label={`تغییر وضعیت خدمت ${srv.title}`}
                          onClick={() => void handleToggleServiceActive(srv)}
                          dir="ltr"
                          className={`relative inline-flex h-6 w-11 shrink-0 cursor-pointer items-center rounded-full border-2 border-transparent transition-colors duration-200 ease-in-out focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring ${
                            srv.is_active
                              ? "bg-success"
                              : "bg-muted-foreground/30"
                          }`}
                        >
                          <span
                            className={`pointer-events-none inline-block h-5 w-5 transform rounded-full bg-card shadow-sm transition-transform duration-200 ease-in-out ${
                              srv.is_active ? "translate-x-5" : "translate-x-0"
                            }`}
                          />
                        </button>
                      </div>
                    </div>
                  ))
                )}
              </div>
            </CardContent>
          </Card>
        </div>
      )}

      {/* TAB 4: Patients, Rules & FollowUpSchedules */}
      {activeTab === "retention" && (
        <RetentionPage
          onOpenUserFollowUp={(tokenCode) => navigate(`/followup/${tokenCode}`)}
        />
      )}

      {/* TAB 5: Broadcast Discount Campaigns */}
      {activeTab === "campaigns" && activeTenantId && (
        <BroadcastCampaignsTab
          tenantId={activeTenantId}
          tenantName={activeTenant?.name}
        />
      )}

      {/* TAB 6: Tenant Notifications */}
      {activeTab === "notifications" && <NotificationsPage />}

      {/* Fake Payment Modal for Subscription Purchase/Renewal */}
      <FakePaymentModal
        open={payingPlan !== null}
        title="پرداخت حق اشتراک پنل کسب‌وکار"
        description="با تایید پرداخت موفق، پلن انتخاب‌شده برای سازمان شما فعال شده و سهمیه پیامک به‌روزرسانی می‌شود."
        tenantId={activeTenantId}
        tenantName={activeTenant?.name || "سازمان من"}
        amount={payingPlan?.monthly_price || "0"}
        transactionType="subscription"
        planId={payingPlan?.id}
        isDemoMode={isDemoMode}
        onSuccess={async (res) => {
          if (res.subscription) {
            applySubscriptionUpdate(res.subscription);
          } else if (payingPlan) {
            const hasActive =
              activeSubscription &&
              (activeSubscription.status === "active" ||
                activeSubscription.status === "trial") &&
              new Date(activeSubscription.ends_at).getTime() > Date.now();
            const baseEnd = hasActive
              ? new Date(activeSubscription.ends_at).getTime()
              : Date.now();
            const prevUsed = hasActive ? activeSubscription.used_quota : 0;
            const prevRemaining = hasActive
              ? activeSubscription.remaining_quota
              : 0;
            const newRemaining = prevRemaining + payingPlan.message_quota;
            applySubscriptionUpdate({
              id: hasActive ? activeSubscription.id : `sub-${Date.now()}`,
              tenant_id: activeTenantId,
              plan: payingPlan.id,
              plan_detail: payingPlan,
              status: "active",
              starts_at: hasActive
                ? activeSubscription.starts_at
                : new Date().toISOString(),
              ends_at: new Date(baseEnd + 30 * 86400 * 1000).toISOString(),
              used_quota: prevUsed,
              total_quota: prevUsed + newRemaining,
              remaining_quota: newRemaining,
              created_at: hasActive
                ? activeSubscription.created_at
                : new Date().toISOString(),
            });
          }
          await Promise.all([refreshTenantData(), refreshMe()]);
          setFeedback(
            `اشتراک «${payingPlan?.name || ""}» با کد رهگیری ${res.gatewayRef} فعال شد.`
          );
          setPayingPlan(null);
        }}
        onFailure={(msg) => setErrorMsg(msg)}
        onClose={() => setPayingPlan(null)}
      />
    </div>
  );
}
