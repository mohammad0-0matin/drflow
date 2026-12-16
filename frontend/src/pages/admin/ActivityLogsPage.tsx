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

type LogSource = "gateway" | "tenant" | "retention" | "notification";

export function ActivityLogsPage() {
  const { activeTenantId, isDemoMode } = useTenant();
  const [source, setSource] = useState<LogSource>("gateway");
  const [gatewayLogs, setGatewayLogs] = useState<GatewayActivityLog[]>([]);
  const [serviceLogs, setServiceLogs] = useState<ServiceActivityLog[]>([]);
  const [loading, setLoading] = useState<boolean>(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const loadLogs = useCallback(async () => {
    setLoading(true);
    setErrorMsg(null);

    if (isDemoMode) {
      if (source === "gateway") {
        setGatewayLogs(
          DEMO_GATEWAY_LOGS.filter(
            (l) => !activeTenantId || l.tenant_id === activeTenantId
          )
        );
      } else {
        setServiceLogs(
          DEMO_SERVICE_LOGS.filter((l) => l.tenant_id === activeTenantId)
        );
      }
      setLoading(false);
      return;
    }

    try {
      if (source === "gateway") {
        const list = await gatewayApi.getGatewayActivityLogs(activeTenantId || null);
        setGatewayLogs(list);
      } else {
        if (!activeTenantId) {
          setServiceLogs([]);
        } else {
          const list = await gatewayApi.listServiceActivityLogs(activeTenantId, source);
          setServiceLogs(list);
        }
      }
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "خطا در دریافت لاگ فعالیت‌ها");
    } finally {
      setLoading(false);
    }
  }, [activeTenantId, isDemoMode, source]);

  useEffect(() => {
    void loadLogs();
  }, [loadLogs]);

  const tabs: { id: LogSource; label: string }[] = [
    { id: "gateway", label: "درگاه API Gateway" },
    { id: "tenant", label: "سرویس مستأجر و اشتراک" },
    { id: "retention", label: "سرویس موتور بازگشت" },
    { id: "notification", label: "سرویس اعلان" },
  ];

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-extrabold text-foreground">
            لاگ فعالیت‌ها و ردیابی رویدادها (`Activity Logs`)
          </h1>
          <p className="text-sm text-muted-foreground">
            مشاهده رخدادهای API Gateway و هر ۳ میکروسرویس همراه با `tenant_id`، `correlation_id` و `event_id`
          </p>
        </div>
        <Button variant="outline" onClick={() => void loadLogs()} disabled={loading}>
          <RefreshCw className={`h-4 w-4 ${loading ? "animate-spin" : ""}`} />
          بروزرسانی لاگ‌ها
        </Button>
      </div>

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
            ردیابی سرتاسری درخواست‌های HTTP و رویدادهای غیرهمزمان RabbitMQ
          </CardDescription>
        </CardHeader>
        <CardContent>
          {source === "gateway" ? (
            <div className="w-full overflow-x-auto">
              <table className="w-full text-right text-sm">
                <thead>
                  <tr className="border-b border-border text-xs text-muted-foreground">
                    <th className="py-2.5 pl-4 font-semibold">متد / مسیر</th>
                    <th className="py-2.5 pl-4 font-semibold">سرویس مقصد</th>
                    <th className="py-2.5 pl-4 font-semibold">وضعیت</th>
                    <th className="py-2.5 pl-4 font-semibold">زمان (ms)</th>
                    <th className="py-2.5 pl-4 font-semibold">Correlation ID</th>
                    <th className="py-2.5 font-semibold">زمان ثبت</th>
                  </tr>
                </thead>
                <tbody>
                  {gatewayLogs.length === 0 ? (
                    <tr>
                      <td colSpan={6} className="py-4 text-center text-xs text-muted-foreground">
                        لاگی در Gateway ثبت نشده است.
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
                  رکورد لاگ فعالیتی برای این سرویس یافت نشد.
                </p>
              ) : (
                serviceLogs.map((log) => (
                  <div
                    key={log.id}
                    className="flex flex-col gap-2 rounded-lg border border-border bg-muted/20 p-3 text-sm"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex items-center gap-2">
                        <Badge variant="primary">{log.action}</Badge>
                        <Badge variant="default">{log.actor_type}</Badge>
                      </div>
                      <span className="text-xs text-muted-foreground">
                        {formatPersianDateTime(log.created_at)}
                      </span>
                    </div>
                    <p className="text-foreground">{log.description}</p>
                    <div className="flex flex-wrap gap-4 font-mono text-[11px] text-muted-foreground">
                      <span>CID: {log.correlation_id || "—"}</span>
                      {log.event_id && <span>Event ID: {log.event_id}</span>}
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
