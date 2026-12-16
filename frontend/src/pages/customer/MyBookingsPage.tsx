import { useCallback, useEffect, useState } from "react";
import { CalendarPlus, ClipboardList, RefreshCw } from "lucide-react";
import { useAuth } from "../../context/AuthContext";
import { useTenant } from "../../context/TenantContext";
import { GatewayConnectionError, gatewayApi } from "../../lib/api";
import { DEMO_APPOINTMENTS } from "../../lib/demoData";
import {
  formatCurrencyToman,
  formatPersianDateTime,
  translateLabel,
} from "../../lib/format";
import { navigate } from "../../lib/router";
import type { Appointment } from "../../lib/types";
import { SetPasswordCard } from "../../components/auth/SetPasswordCard";
import { Badge, statusBadgeVariant } from "../../components/ui/Badge";
import { Button } from "../../components/ui/Button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "../../components/ui/Card";

export function MyBookingsPage() {
  const { user } = useAuth();
  const { isDemoMode } = useTenant();
  const [appointments, setAppointments] = useState<Appointment[]>([]);
  const [loading, setLoading] = useState(true);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const loadMyBookings = useCallback(async () => {
    setLoading(true);
    setErrorMsg(null);
    if (isDemoMode) {
      setAppointments(DEMO_APPOINTMENTS);
      setLoading(false);
      return;
    }
    try {
      const res = await gatewayApi.listMyAppointments();
      setAppointments(res.results);
    } catch (err) {
      if (err instanceof GatewayConnectionError) {
        setAppointments(DEMO_APPOINTMENTS);
      } else {
        setErrorMsg(
          err instanceof Error ? err.message : "خطا در دریافت لیست رزروها"
        );
      }
    } finally {
      setLoading(false);
    }
  }, [isDemoMode]);

  useEffect(() => {
    void loadMyBookings();
  }, [loadMyBookings]);

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-extrabold text-foreground">
            رزروهای من
          </h1>
          <p className="text-sm text-muted-foreground">
            نوبت‌های ثبت‌شده برای شماره{" "}
            <span className="font-mono font-semibold text-foreground" dir="ltr">
              {user?.phone || "—"}
            </span>
          </p>
        </div>
        <div className="flex gap-2">
          <Button
            size="sm"
            variant="outline"
            onClick={() => void loadMyBookings()}
            disabled={loading}
          >
            <RefreshCw className={`h-4 w-4 ${loading ? "animate-spin" : ""}`} />
            بروزرسانی
          </Button>
          <Button size="sm" onClick={() => navigate("/book")}>
            <CalendarPlus className="h-4 w-4" />
            رزرو نوبت جدید
          </Button>
        </div>
      </div>

      {errorMsg && (
        <div className="rounded-lg border border-destructive/30 bg-destructive/10 px-4 py-2.5 text-sm text-destructive">
          {errorMsg}
        </div>
      )}

      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <ClipboardList className="h-5 w-5 text-primary" />
            تاریخچه نوبت‌ها و وضعیت مراجعه
          </CardTitle>
          <CardDescription>
            تمامی رزروهای آنلاین و وضعیت پیش‌پرداخت و پیگیری هر نوبت
          </CardDescription>
        </CardHeader>
        <CardContent>
          {loading ? (
            <div className="h-28 animate-pulse rounded-xl bg-muted" />
          ) : appointments.length === 0 ? (
            <div className="flex flex-col items-center gap-3 py-8 text-center">
              <p className="text-sm text-muted-foreground">
                هنوز نوبتی برای شما ثبت نشده است.
              </p>
              <Button size="sm" onClick={() => navigate("/book")}>
                <CalendarPlus className="h-4 w-4" />
                همین الان نوبت رزرو کنید
              </Button>
            </div>
          ) : (
            <div className="w-full overflow-x-auto">
              <table className="w-full text-right text-sm">
                <thead>
                  <tr className="border-b border-border text-xs text-muted-foreground">
                    <th className="py-2.5 pl-4">خدمت</th>
                    <th className="py-2.5 pl-4">تاریخ و ساعت</th>
                    <th className="py-2.5 pl-4">تعرفه خدمت</th>
                    <th className="py-2.5 pl-4">پیش‌پرداخت</th>
                    <th className="py-2.5">وضعیت</th>
                  </tr>
                </thead>
                <tbody>
                  {appointments.map((appt) => (
                    <tr key={appt.id} className="border-b border-border/60">
                      <td className="py-3 pl-4 font-semibold text-foreground">
                        {appt.service_title}
                      </td>
                      <td className="py-3 pl-4 text-xs text-muted-foreground">
                        {formatPersianDateTime(appt.scheduled_at)}
                      </td>
                      <td className="py-3 pl-4 text-xs">
                        {formatCurrencyToman(appt.service_price)}
                      </td>
                      <td className="py-3 pl-4 text-xs">
                        {appt.prepayment_paid ? (
                          <Badge variant="success">
                            {formatCurrencyToman(appt.prepayment_amount)} (
                            {appt.payment_ref || "پرداخت‌شده"})
                          </Badge>
                        ) : (
                          <Badge variant="muted">ندارد</Badge>
                        )}
                      </td>
                      <td className="py-3">
                        <Badge variant={statusBadgeVariant(appt.status)}>
                          {translateLabel(appt.status)}
                        </Badge>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </CardContent>
      </Card>

      <SetPasswordCard />
    </div>
  );
}
