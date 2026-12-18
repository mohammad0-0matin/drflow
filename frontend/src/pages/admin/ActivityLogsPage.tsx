import { useCallback, useEffect, useState } from "react";
import { Activity, RefreshCw } from "lucide-react";
import { useTenant } from "../../context/TenantContext";
import { gatewayApi } from "../../lib/api";
import { DEMO_GATEWAY_LOGS, DEMO_SERVICE_LOGS } from "../../lib/demoData";
import { formatPersianDateTime, formatPersianNumber } from "../../lib/format";
import type { GatewayActivityLog, ServiceActivityLog } from "../../lib/types";
import { Badge } from "../../components/ui/Badge";
import { Button } from "../../components/ui/Button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "../../components/ui/Card";
import { Select } from "../../components/ui/Select";

type LogSource = "gateway" | "tenant" | "retention" | "notification";

export function ActivityLogsPage() {
  const { tenants, isDemoMode } = useTenant();
  const [source, setSource] = useState<LogSource>("gateway");
  const [selectedTenantId, setSelectedTenantId] = useState<string>("");
  const [autoRefresh, setAutoRefresh] = useState<boolean>(true);
  const [lastUpdatedAt, setLastUpdatedAt] = useState<string | null>(null);
  const [gatewayLogs, setGatewayLogs] = useState<GatewayActivityLog[]>([]);
  const [serviceLogs, setServiceLogs] = useState<ServiceActivityLog[]>([]);
  const [loading, setLoading] = useState<boolean>(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const tenantNameMap = new Map(tenants.map((t) => [t.id, t.name]));

  const loadLogs = useCallback(
    async (silent = false) => {
      if (!silent) {
        setLoading(true);
      }
      setErrorMsg(null);

      if (isDemoMode) {
        if (source === "gateway") {
          setGatewayLogs(
            DEMO_GATEWAY_LOGS.filter(
              (l) => !selectedTenantId || l.tenant_id === selectedTenantId
            )
          );
        } else {
          setServiceLogs(
            DEMO_SERVICE_LOGS.filter(
              (l) => !selectedTenantId || l.tenant_id === selectedTenantId
            )
          );
        }
        setLastUpdatedAt(new Date().toISOString());
        if (!silent) {
          setLoading(false);
        }
        return;
      }

      try {
        if (source === "gateway") {
          const list = await gatewayApi.getGatewayActivityLogs(
            selectedTenantId || null
          );
          setGatewayLogs(list);
        } else if (selectedTenantId) {
          const list = await gatewayApi.listServiceActivityLogs(
            selectedTenantId,
            source
          );
          setServiceLogs(list);
        } else if (tenants.length > 0) {
          const settled = await Promise.allSettled(
            tenants.map((t) => gatewayApi.listServiceActivityLogs(t.id, source))
          );
          const merged: ServiceActivityLog[] = [];
          for (const res of settled) {
            if (res.status === "fulfilled") {
              merged.push(...res.value);
            }
          }
          merged.sort(
            (a, b) =>
              new Date(b.created_at).getTime() - new Date(a.created_at).getTime()
          );
          setServiceLogs(merged);
        } else {
          setServiceLogs([]);
        }
        setLastUpdatedAt(new Date().toISOString());
      } catch (err) {
        setErrorMsg(
          err instanceof Error ? err.message : "خطا در دریافت گزارش فعالیت‌ها"
        );
      } finally {
        if (!silent) {
          setLoading(false);
        }
      }
    },
    [isDemoMode, selectedTenantId, source, tenants]
  );

  useEffect(() => {
    void loadLogs(false);
  }, [loadLogs]);

  useEffect(() => {
    if (!autoRefresh) return;
    const timer = window.setInterval(() => {
      void loadLogs(true);
    }, 5000);
    return () => window.clearInterval(timer);
  }, [autoRefresh, loadLogs]);

  const tabs: { id: LogSource; label: string }[] = [
    { id: "gateway", label: "درگاه سامانه" },
    { id: "tenant", label: "سازمان و اشتراک" },
    { id: "retention", label: "نوبت‌دهی و بازگشت" },
    { id: "notification", label: "ارسال پیامک و اعلان" },
  ];

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-extrabold text-foreground">
            گزارش فعالیت‌ها و ردیابی رویدادها
          </h1>
          <p className="text-sm text-muted-foreground">
            مشاهده رخدادهای درگاه سامانه و بخش‌های مختلف به‌همراه کد رهگیری و شناسه رویداد
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <div className="w-52">
            <Select
              value={selectedTenantId}
              onChange={(e) => setSelectedTenantId(e.target.value)}
              aria-label="فیلتر بر اساس سازمان"
            >
              <option value="">همه سازمان‌ها و کلینیک‌ها</option>
              {tenants.map((t) => (
                <option key={t.id} value={t.id}>
                  {t.name}
                </option>
              ))}
            </Select>
          </div>
          <label className="flex cursor-pointer items-center gap-2 rounded-lg border border-border bg-card px-3 py-2 text-xs text-foreground">
            <input
              type="checkbox"
              checked={autoRefresh}
              onChange={(e) => setAutoRefresh(e.target.checked)}
            />
            <span
              className={`h-2 w-2 rounded-full ${
                autoRefresh ? "animate-pulse bg-success" : "bg-muted-foreground"
              }`}
            />
            بروزرسانی خودکار (۵ ثانیه)
          </label>
          <Button
            variant="outline"
            onClick={() => void loadLogs(false)}
            disabled={loading}
          >
            <RefreshCw className={`h-4 w-4 ${loading ? "animate-spin" : ""}`} />
            بروزرسانی گزارش‌ها
          </Button>
        </div>
      </div>

      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap gap-2">
          {tabs.map((t) => (
            <Button
              key={t.id}
              size="sm"
              variant={source === t.id ? "primary" : "outline"}
              onClick={() => setSource(t.id)}
            >
              {t.label}
            </Button>
          ))}
        </div>
        {lastUpdatedAt && (
          <span className="text-xs text-muted-foreground">
            آخرین بروزرسانی: {formatPersianDateTime(lastUpdatedAt)}
          </span>
        )}
      </div>

      {errorMsg && (
        <div className="rounded-xl border border-destructive/40 bg-destructive/10 p-3 text-sm text-destructive">
          {errorMsg}
        </div>
      )}

      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <Activity className="h-4 w-4 text-primary" />
            {tabs.find((t) => t.id === source)?.label}
          </CardTitle>
          <CardDescription>
            ردیابی سرتاسری درخواست‌ها و رویدادهای ثبت‌شده در سامانه
          </CardDescription>
        </CardHeader>
        <CardContent>
          {source === "gateway" ? (
            <div className="w-full overflow-x-auto">
              <table className="w-full text-right text-sm">
                <thead>
                  <tr className="border-b border-border text-xs text-muted-foreground">
                    <th className="py-2.5 pl-4 font-semibold">عملیات</th>
                    <th className="py-2.5 pl-4 font-semibold">بخش مقصد</th>
                    <th className="py-2.5 pl-4 font-semibold">سازمان</th>
                    <th className="py-2.5 pl-4 font-semibold">وضعیت</th>
                    <th className="py-2.5 pl-4 font-semibold">زمان پاسخ (ms)</th>
                    <th className="py-2.5 pl-4 font-semibold">کد رهگیری</th>
                    <th className="py-2.5 font-semibold">زمان ثبت</th>
                  </tr>
                </thead>
                <tbody>
                  {gatewayLogs.length === 0 ? (
                    <tr>
                      <td colSpan={7} className="py-4 text-center text-xs text-muted-foreground">
                        هنوز گزارشی در درگاه سامانه ثبت نشده است.
                      </td>
                    </tr>
                  ) : (
                    gatewayLogs.map((log, i) => (
                      <tr key={`${log.correlation_id}-${i}`} className="border-b border-border/60">
                        <td className="py-3 pl-4 font-mono text-xs" dir="ltr">
                          {log.method} {log.path}
                        </td>
                        <td className="py-3 pl-4 font-mono text-xs text-muted-foreground">
                          {log.target_service}
                        </td>
                        <td className="py-3 pl-4 text-xs text-foreground">
                          {log.tenant_id
                            ? tenantNameMap.get(log.tenant_id) || `${log.tenant_id.slice(0, 8)}...`
                            : "عمومی"}
                        </td>
                        <td className="py-3 pl-4">
                          <Badge variant={log.status_code < 400 ? "success" : "destructive"}>
                            {formatPersianNumber(log.status_code)}
                          </Badge>
                        </td>
                        <td className="py-3 pl-4 text-xs text-muted-foreground">
                          {formatPersianNumber(log.duration_ms)}
                        </td>
                        <td className="py-3 pl-4 font-mono text-xs text-primary">
                          {log.correlation_id.slice(0, 13)}...
                        </td>
                        <td className="py-3 text-xs text-muted-foreground">
                          {formatPersianDateTime(log.timestamp)}
                        </td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          ) : (
            <div className="flex flex-col gap-3">
              {serviceLogs.length === 0 ? (
                <p className="py-4 text-center text-xs text-muted-foreground">
                  رکورد گزارشی برای این بخش یافت نشد.
                </p>
              ) : (
                serviceLogs.map((log) => (
                  <div
                    key={log.id}
                    className="flex flex-col gap-2 rounded-lg border border-border bg-muted/20 p-3 text-sm"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex flex-wrap items-center gap-2">
                        <Badge variant="primary">{log.action}</Badge>
                        <Badge variant="default">{log.actor_type}</Badge>
                        {log.tenant_id && (
                          <Badge variant="muted">
                            {tenantNameMap.get(log.tenant_id) || `${log.tenant_id.slice(0, 8)}...`}
                          </Badge>
                        )}
                      </div>
                      <span className="text-xs text-muted-foreground">
                        {formatPersianDateTime(log.created_at)}
                      </span>
                    </div>
                    <p className="text-foreground">{log.description}</p>
                    <div className="flex flex-wrap gap-4 font-mono text-[11px] text-muted-foreground">
                      <span>کد رهگیری: {log.correlation_id || "—"}</span>
                      {log.event_id && <span>شناسه رویداد: {log.event_id}</span>}
                    </div>
                  </div>
                ))
              )}
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
