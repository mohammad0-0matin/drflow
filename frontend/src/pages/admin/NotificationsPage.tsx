import { useCallback, useEffect, useState } from "react";
import { Bell, CheckCheck, RotateCcw, ShieldAlert } from "lucide-react";
import { useTenant } from "../../context/TenantContext";
import { gatewayApi } from "../../lib/api";
import { DEMO_DISPATCHES, DEMO_PREFERENCES } from "../../lib/demoData";
import {
  formatPersianDateTime,
  formatPersianNumber,
  translateLabel,
} from "../../lib/format";
import type { MessageDispatch, NotificationPreference } from "../../lib/types";
import { Badge, statusBadgeVariant } from "../../components/ui/Badge";
import { Button } from "../../components/ui/Button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "../../components/ui/Card";

export function NotificationsPage() {
  const { activeTenantId, isDemoMode } = useTenant();
  const [dispatches, setDispatches] = useState<MessageDispatch[]>([]);
  const [preferences, setPreferences] = useState<NotificationPreference[]>([]);
  const [feedback, setFeedback] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const loadData = useCallback(async () => {
    if (!activeTenantId) return;
    setErrorMsg(null);
    if (isDemoMode) {
      setDispatches(DEMO_DISPATCHES.filter((d) => d.tenant_id === activeTenantId));
      setPreferences(DEMO_PREFERENCES.filter((p) => p.tenant_id === activeTenantId));
      return;
    }
    try {
      const [dList, pList] = await Promise.all([
        gatewayApi.listDispatches(activeTenantId),
        gatewayApi.listPreferences(activeTenantId),
      ]);
      setDispatches(dList);
      setPreferences(pList);
    } catch (err) {
      setErrorMsg(
        err instanceof Error ? err.message : "خطا در دریافت وضعیت ارسال اعلان‌ها"
      );
    }
  }, [activeTenantId, isDemoMode]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  async function handleRetry(dispatchId: string) {
    setFeedback(null);
    setErrorMsg(null);
    try {
      if (isDemoMode) {
        setDispatches((prev) =>
          prev.map((d) =>
            d.id === dispatchId
              ? {
                  ...d,
                  status: "sent",
                  retry_count: d.retry_count + 1,
                  error_message: "",
                  sent_at: new Date().toISOString(),
                }
              : d
          )
        );
        setFeedback("تلاش مجدد ارسال در حالت دمو با موفقیت انجام شد.");
      } else {
        const updated = await gatewayApi.retryDispatch(activeTenantId, dispatchId);
        setDispatches((prev) => prev.map((d) => (d.id === dispatchId ? updated : d)));
        setFeedback("تلاش مجدد ارسال انجام و نتیجه در DeliveryLog ثبت شد.");
      }
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "خطا در تلاش مجدد ارسال");
    }
  }

  async function handleMarkDelivered(dispatchId: string) {
    setFeedback(null);
    setErrorMsg(null);
    try {
      if (isDemoMode) {
        setDispatches((prev) =>
          prev.map((d) => (d.id === dispatchId ? { ...d, status: "delivered" } : d))
        );
        setFeedback("وضعیت تحویل نهایی ثبت شد.");
      } else {
        const updated = await gatewayApi.markDelivered(activeTenantId, dispatchId);
        setDispatches((prev) => prev.map((d) => (d.id === dispatchId ? updated : d)));
        setFeedback("وضعیت ارسال به تحویل‌شده (delivered) تغییر یافت.");
      }
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "خطا در ثبت وضعیت تحویل");
    }
  }

  return (
    <div className="flex flex-col gap-6">
      <div>
        <h1 className="text-2xl font-extrabold text-foreground">
          اعلان‌ها، لاگ تحویل و ترجیحات مخاطبان
        </h1>
        <p className="text-sm text-muted-foreground">
          مشاهده وضعیت ارسال پیام‌های یادآور (`MessageDispatch`)، جزئیات تلاش‌ها (`DeliveryLog`) و لغو اشتراک مخاطبان
        </p>
      </div>

      {feedback && (
        <div className="rounded-xl border border-success/40 bg-success/10 p-3 text-sm text-foreground">
          {feedback}
        </div>
      )}
      {errorMsg && (
        <div className="rounded-xl border border-destructive/40 bg-destructive/10 p-3 text-sm text-destructive">
          {errorMsg}
        </div>
      )}

      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <Bell className="h-4 w-4 text-primary" />
            صف و تاریخچه ارسال اعلان‌ها
          </CardTitle>
          <CardDescription>
            پشتیبانی از تلاش مجدد (`retry`) برای پیام‌های ناموفق/مسدودشده و تایید تحویل (`mark-delivered`)
          </CardDescription>
        </CardHeader>
        <CardContent>
          <div className="flex flex-col gap-4">
            {dispatches.length === 0 ? (
              <p className="py-4 text-center text-xs text-muted-foreground">
                اعلانی برای این سازمان ثبت نشده است.
              </p>
            ) : (
              dispatches.map((d) => (
                <div
                  key={d.id}
                  className="flex flex-col gap-3 rounded-xl border border-border bg-muted/20 p-4"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex flex-wrap items-center gap-2">
                      <Badge variant={statusBadgeVariant(d.status)}>
                        {translateLabel(d.status)}
                      </Badge>
                      <Badge variant="default">{translateLabel(d.channel)}</Badge>
                      <span className="font-mono text-xs text-foreground" dir="ltr">
                        {d.recipient_phone || d.recipient_email}
                      </span>
                    </div>
                    <div className="flex flex-wrap items-center gap-2">
                      {(d.status === "failed" || d.status === "blocked") && (
                        <Button
                          size="sm"
                          variant="outline"
                          onClick={() => void handleRetry(d.id)}
                        >
                          <RotateCcw className="h-3.5 w-3.5" />
                          تلاش مجدد
                        </Button>
                      )}
                      {d.status === "sent" && (
                        <Button
                          size="sm"
                          variant="outline"
                          onClick={() => void handleMarkDelivered(d.id)}
                        >
                          <CheckCheck className="h-3.5 w-3.5" />
                          تایید تحویل
                        </Button>
                      )}
                    </div>
                  </div>

                  <p className="text-sm leading-relaxed text-foreground">
                    {d.rendered_body || "—"}
                  </p>

                  {d.error_message && (
                    <p className="text-xs text-destructive">خطا: {d.error_message}</p>
                  )}

                  <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-muted-foreground">
                    <span>
                      تعداد تلاش مجدد: {formatPersianNumber(d.retry_count)} | ارائه‌دهنده:{" "}
                      <span className="font-mono">{d.provider || "—"}</span>
                    </span>
                    <span>زمان ارسال: {formatPersianDateTime(d.sent_at || d.created_at)}</span>
                  </div>

                  {d.delivery_logs && d.delivery_logs.length > 0 && (
                    <div className="rounded-lg border border-border bg-card p-3">
                      <p className="mb-2 text-xs font-semibold text-muted-foreground">
                        تاریخچه تلاش‌های تحویل (`DeliveryLog`)
                      </p>
                      <div className="flex flex-col gap-1.5">
                        {d.delivery_logs.map((log) => (
                          <div
                            key={log.id}
                            className="flex flex-wrap items-center justify-between gap-2 text-xs"
                          >
                            <span>
                              تلاش #{formatPersianNumber(log.attempt_number)} —{" "}
                              <span className="font-mono">{log.response_code}</span>:{" "}
                              {log.detail}
                            </span>
                            <Badge variant={statusBadgeVariant(log.status)}>
                              {translateLabel(log.status)}
                            </Badge>
                          </div>
                        ))}
                      </div>
                    </div>
                  )}
                </div>
              ))
            )}
          </div>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <ShieldAlert className="h-4 w-4 text-primary" />
            ترجیحات ارتباطی و وضعیت لغو اشتراک مخاطبان
          </CardTitle>
        </CardHeader>
        <CardContent>
          <div className="overflow-x-auto">
            <table className="w-full text-right text-sm">
              <thead>
                <tr className="border-b border-border text-xs text-muted-foreground">
                  <th className="py-2.5 pl-4 font-semibold">شماره / ایمیل</th>
                  <th className="py-2.5 pl-4 font-semibold">پیامک</th>
                  <th className="py-2.5 pl-4 font-semibold">ایمیل</th>
                  <th className="py-2.5 pl-4 font-semibold">لغو اشتراک</th>
                  <th className="py-2.5 font-semibold">توکن لغو اشتراک</th>
                </tr>
              </thead>
              <tbody>
                {preferences.length === 0 ? (
                  <tr>
                    <td colSpan={5} className="py-4 text-center text-xs text-muted-foreground">
                      رکورد ترجیحات برای این سازمان ثبت نشده است.
                    </td>
                  </tr>
                ) : (
                  preferences.map((pref) => (
                    <tr key={pref.id} className="border-b border-border/60">
                      <td className="py-3 pl-4 font-mono text-xs" dir="ltr">
                        {pref.recipient_phone || pref.recipient_email}
                      </td>
                      <td className="py-3 pl-4 text-xs">
                        {pref.allow_sms ? "مجاز" : "غیرفعال"}
                      </td>
                      <td className="py-3 pl-4 text-xs">
                        {pref.allow_email ? "مجاز" : "غیرفعال"}
                      </td>
                      <td className="py-3 pl-4">
                        <Badge variant={pref.opted_out ? "destructive" : "success"}>
                          {pref.opted_out ? "لغو اشتراک کرده" : "فعال"}
                        </Badge>
                      </td>
                      <td className="py-3 font-mono text-xs text-primary">
                        {pref.unsubscribe_token}
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </CardContent>
      </Card>
    </div>
  );
}
