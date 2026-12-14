import { useEffect, useState } from "react";
import {
  Activity,
  BarChart3,
  CheckCircle2,
  Coins,
  Server,
  TrendingUp,
} from "lucide-react";
import { useTenant } from "../../context/TenantContext";
import { gatewayApi } from "../../lib/api";
import {
  DEMO_ROI,
  DEMO_SERVICES_HEALTH,
} from "../../lib/demoData";
import {
  formatCurrencyToman,
  formatPersianNumber,
  translateLabel,
} from "../../lib/format";
import type { ROIMetrics, ServicesHealthResponse } from "../../lib/types";
import { Badge, statusBadgeVariant } from "../../components/ui/Badge";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "../../components/ui/Card";
import { DashboardSkeleton } from "../../components/ui/Skeleton";

export function OverviewPage() {
  const { activeTenantId, activeTenant, activeSubscription, isDemoMode } = useTenant();
  const [roi, setRoi] = useState<ROIMetrics | null>(null);
  const [health, setHealth] = useState<ServicesHealthResponse | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    async function load() {
      if (!activeTenantId) {
        setLoading(false);
        return;
      }
      setLoading(true);
      setErrorMsg(null);

      if (isDemoMode) {
        setRoi(
          DEMO_ROI[activeTenantId] || {
            tenant_id: activeTenantId,
            total_schedules: 0,
            status_breakdown: { pending: 0, queued: 0, sent: 0, converted: 0, cancelled: 0, paused: 0 },
            converted_count: 0,
            conversion_rate_percent: 0,
            total_revenue: "0.00",
            total_cost: "0.00",
            net_profit: "0.00",
            roi_percent: 0,
          }
        );
        setHealth(DEMO_SERVICES_HEALTH);
        setLoading(false);
        return;
      }

      try {
        const [roiData, healthData] = await Promise.all([
          gatewayApi.getRoiAnalytics(activeTenantId),
          gatewayApi.getServicesHealth().catch(() => DEMO_SERVICES_HEALTH),
        ]);
        if (!cancelled) {
          setRoi(roiData);
          setHealth(healthData);
        }
      } catch (err) {
        if (!cancelled) {
          setErrorMsg(
            err instanceof Error ? err.message : "خطا در دریافت آمار عملکرد سازمان"
          );
          setRoi(DEMO_ROI[activeTenantId] || null);
        }
      } finally {
        if (!cancelled) setLoading(false);
      }
    }
    void load();
    return () => {
      cancelled = true;
    };
  }, [activeTenantId, isDemoMode]);

  if (loading) {
    return <DashboardSkeleton />;
  }

  const quotaTotal = activeSubscription?.plan_detail?.message_quota ?? 1000;
  const quotaUsed = activeSubscription?.used_quota ?? 0;
  const quotaPercent = Math.min(100, Math.round((quotaUsed / Math.max(1, quotaTotal)) * 100));

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-extrabold text-foreground">
            نمای کلی و گزارش بازگشت سرمایه (ROI)
          </h1>
          <p className="text-sm text-muted-foreground">
            خلاصه وضعیت اشتراک، سهمیه پیام و اثربخشی کمپین‌های بازگشت برای{" "}
            <span className="font-semibold text-foreground">
              {activeTenant?.name || "سازمان انتخاب‌شده"}
            </span>
          </p>
        </div>
        {activeSubscription && (
          <Badge variant={statusBadgeVariant(activeSubscription.status)}>
            وضعیت اشتراک: {translateLabel(activeSubscription.status)}
          </Badge>
        )}
      </div>

      {errorMsg && (
        <div className="rounded-xl border border-destructive/40 bg-destructive/10 p-4 text-sm text-destructive">
          {errorMsg}
        </div>
      )}

      {activeSubscription?.status === "suspended" && (
        <div className="rounded-xl border border-warning/40 bg-warning/10 p-4 text-sm text-foreground">
          اشتراک این سازمان در وضعیت <strong>تعلیق</strong> است. پردازش سررسیدهای جدید و ارسال پیام‌ها تا زمان فعال‌سازی مجدد متوقف خواهد بود.
        </div>
      )}

      <div className="grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-4">
        <Card>
          <CardHeader className="pb-2">
            <CardDescription className="flex items-center justify-between">
              <span>درآمد بازگشتی</span>
              <Coins className="h-4 w-4 text-primary" />
            </CardDescription>
            <CardTitle className="text-xl">
              {formatCurrencyToman(roi?.total_revenue ?? "0")}
            </CardTitle>
          </CardHeader>
          <CardContent>
            <p className="text-xs text-muted-foreground">
              سود خالص: {formatCurrencyToman(roi?.net_profit ?? "0")}
            </p>
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="pb-2">
            <CardDescription className="flex items-center justify-between">
              <span>نسبت بازگشت سرمایه (ROI)</span>
              <TrendingUp className="h-4 w-4 text-success" />
            </CardDescription>
            <CardTitle className="text-xl text-success">
              {formatPersianNumber(roi?.roi_percent ?? 0)}٪
            </CardTitle>
          </CardHeader>
          <CardContent>
            <p className="text-xs text-muted-foreground">
              هزینه تخمینی کمپین: {formatCurrencyToman(roi?.total_cost ?? "0")}
            </p>
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="pb-2">
            <CardDescription className="flex items-center justify-between">
              <span>نرخ تبدیل پیگیری‌ها</span>
              <CheckCircle2 className="h-4 w-4 text-primary" />
            </CardDescription>
            <CardTitle className="text-xl">
              {formatPersianNumber(roi?.conversion_rate_percent ?? 0)}٪
            </CardTitle>
          </CardHeader>
          <CardContent>
            <p className="text-xs text-muted-foreground">
              {formatPersianNumber(roi?.converted_count ?? 0)} بازگشت موفق از{" "}
              {formatPersianNumber(roi?.total_schedules ?? 0)} زمان‌بندی
            </p>
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="pb-2">
            <CardDescription className="flex items-center justify-between">
              <span>مصرف سهمیه پیام اشتراک</span>
              <BarChart3 className="h-4 w-4 text-primary" />
            </CardDescription>
            <CardTitle className="text-xl">
              {formatPersianNumber(quotaUsed)} / {formatPersianNumber(quotaTotal)}
            </CardTitle>
          </CardHeader>
          <CardContent>
            <div className="h-2 w-full overflow-hidden rounded-full bg-muted">
              <div
                className="h-full rounded-full bg-primary transition-all duration-300"
                style={{ width: `${quotaPercent}%` }}
              />
            </div>
            <p className="mt-1.5 text-xs text-muted-foreground">
              {formatPersianNumber(quotaPercent)}٪ از سهمیه ماهانه مصرف شده است
            </p>
          </CardContent>
        </Card>
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <Activity className="h-4 w-4 text-primary" />
              تفکیک وضعیت زمان‌بندی‌های پیگیری
            </CardTitle>
            <CardDescription>
              توزیع مراجعان در چرخه یادآوری تا بازگشت موفق
            </CardDescription>
          </CardHeader>
          <CardContent>
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
              {Object.entries(roi?.status_breakdown || {}).map(([key, count]) => (
                <div
                  key={key}
                  className="flex flex-col gap-1 rounded-lg border border-border bg-muted/40 p-3"
                >
                  <Badge variant={statusBadgeVariant(key)} className="w-fit">
                    {translateLabel(key)}
                  </Badge>
                  <span className="text-lg font-bold text-foreground">
                    {formatPersianNumber(count)}
                  </span>
                </div>
              ))}
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <Server className="h-4 w-4 text-primary" />
              وضعیت سلامت میکروسرویس‌ها (API Gateway)
            </CardTitle>
            <CardDescription>
              پایش زنده سرویس‌های مستقل متصل از طریق درگاه واحد
            </CardDescription>
          </CardHeader>
          <CardContent>
            <div className="flex flex-col gap-3">
              {Object.entries(health?.services || {}).map(([svcName, info]) => (
                <div
                  key={svcName}
                  className="flex items-center justify-between rounded-lg border border-border bg-muted/40 px-4 py-3"
                >
                  <div>
                    <p className="font-mono text-xs font-semibold text-foreground">
                      {svcName}
                    </p>
                    <p className="text-xs text-muted-foreground">
                      HTTP {formatPersianNumber(info.http_status)}
                    </p>
                  </div>
                  <Badge variant={statusBadgeVariant(info.status)}>
                    {info.status === "ok"
                      ? "سالم"
                      : info.status === "demo"
                        ? "دمو"
                        : "ناموفق"}
                  </Badge>
                </div>
              ))}
            </div>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
