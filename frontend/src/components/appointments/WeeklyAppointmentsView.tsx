import { useMemo, useState, type FormEvent } from "react";
import {
  Calendar,
  CalendarPlus,
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  ClipboardCheck,
  List,
  Plus,
  RefreshCw,
  UserX,
  X,
  XCircle,
} from "lucide-react";
import { gatewayApi } from "../../lib/api";
import {
  formatPersianDateTime,
  translateLabel,
} from "../../lib/format";
import type { Appointment, ServiceItem } from "../../lib/types";
import { Badge, statusBadgeVariant } from "../ui/Badge";
import { Button } from "../ui/Button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "../ui/Card";
import { Input } from "../ui/Input";
import { Select } from "../ui/Select";

interface WeeklyAppointmentsViewProps {
  tenantId: string;
  appointments: Appointment[];
  services: ServiceItem[];
  statusFilter: string;
  isDemoMode: boolean;
  onChangeStatusFilter: (status: string) => void;
  onRefresh: () => Promise<void>;
  onAppointmentCreated: (appt: Appointment) => void;
  onUpdateStatus: (
    appointmentId: string,
    newStatus: "completed" | "no_show" | "cancelled"
  ) => Promise<void>;
  onError: (msg: string) => void;
  onFeedback: (msg: string) => void;
}

const PERSIAN_WEEKDAYS = [
  "شنبه",
  "یکشنبه",
  "دوشنبه",
  "سه‌شنبه",
  "چهارشنبه",
  "پنج‌شنبه",
  "جمعه",
];

function getSaturdayStart(anchor: Date): Date {
  const d = new Date(anchor);
  d.setHours(0, 0, 0, 0);
  // JS getDay(): Sun=0, Mon=1, ..., Sat=6 -> offset from Saturday
  const diffFromSat = (d.getDay() + 1) % 7;
  d.setDate(d.getDate() - diffFromSat);
  return d;
}

function toLocalDateKey(date: Date): string {
  const y = date.getFullYear();
  const m = String(date.getMonth() + 1).padStart(2, "0");
  const d = String(date.getDate()).padStart(2, "0");
  return `${y}-${m}-${d}`;
}

function formatDayShort(date: Date): string {
  return new Intl.DateTimeFormat("fa-IR", {
    month: "short",
    day: "numeric",
  }).format(date);
}

function formatTimeOnly(iso: string): string {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "—";
  return new Intl.DateTimeFormat("fa-IR", {
    hour: "2-digit",
    minute: "2-digit",
  }).format(d);
}

export function WeeklyAppointmentsView({
  tenantId,
  appointments,
  services,
  statusFilter,
  isDemoMode,
  onChangeStatusFilter,
  onRefresh,
  onAppointmentCreated,
  onUpdateStatus,
  onError,
  onFeedback,
}: WeeklyAppointmentsViewProps) {
  const [viewMode, setViewMode] = useState<"weekly" | "list">("weekly");
  const [weekOffset, setWeekOffset] = useState(0);

  // Manual appointment modal state
  const [modalOpen, setModalOpen] = useState(false);
  const [serviceId, setServiceId] = useState(services[0]?.id || "");
  const [patientName, setPatientName] = useState("");
  const [patientPhone, setPatientPhone] = useState("");
  const [scheduledAt, setScheduledAt] = useState(() => {
    const d = new Date();
    d.setMinutes(0, 0, 0);
    d.setHours(d.getHours() + 1);
    return `${toLocalDateKey(d)}T${String(d.getHours()).padStart(2, "0")}:00`;
  });
  const [prepaymentPaid, setPrepaymentPaid] = useState(false);
  const [notes, setNotes] = useState("");
  const [creating, setCreating] = useState(false);

  const weekDays = useMemo(() => {
    const base = new Date();
    base.setDate(base.getDate() + weekOffset * 7);
    const sat = getSaturdayStart(base);
    return Array.from({ length: 7 }, (_, i) => {
      const day = new Date(sat);
      day.setDate(sat.getDate() + i);
      return {
        label: PERSIAN_WEEKDAYS[i],
        date: day,
        key: toLocalDateKey(day),
        shortDate: formatDayShort(day),
      };
    });
  }, [weekOffset]);

  const todayKey = toLocalDateKey(new Date());

  const appointmentsByDay = useMemo(() => {
    const map: Record<string, Appointment[]> = {};
    for (const day of weekDays) {
      map[day.key] = [];
    }
    for (const appt of appointments) {
      const d = new Date(appt.scheduled_at);
      if (Number.isNaN(d.getTime())) continue;
      const key = toLocalDateKey(d);
      if (map[key]) {
        map[key].push(appt);
      }
    }
    for (const key of Object.keys(map)) {
      map[key].sort(
        (a, b) =>
          new Date(a.scheduled_at).getTime() - new Date(b.scheduled_at).getTime()
      );
    }
    return map;
  }, [appointments, weekDays]);

  function openManualModalForDay(dayKey?: string) {
    const activeService = services.find((s) => s.is_active) || services[0];
    if (activeService && !serviceId) {
      setServiceId(activeService.id);
    }
    if (dayKey) {
      setScheduledAt(`${dayKey}T10:00`);
    }
    setModalOpen(true);
  }

  async function handleManualCreate(e: FormEvent) {
    e.preventDefault();
    const chosenServiceId = serviceId || services[0]?.id || "";
    if (!chosenServiceId) {
      onError("لطفاً ابتدا حداقل یک خدمت در بخش «خدمات و پیش‌پرداخت» تعریف کنید.");
      return;
    }
    setCreating(true);
    try {
      const isoScheduled = new Date(scheduledAt).toISOString();
      if (isDemoMode) {
        const srv = services.find((s) => s.id === chosenServiceId) || services[0];
        const created: Appointment = {
          id: `appt-${Date.now()}`,
          tenant_id: tenantId,
          patient_phone: patientPhone.trim(),
          patient_name: patientName.trim(),
          service: chosenServiceId,
          service_title: srv?.title || "خدمت کلینیکی",
          service_price: srv?.price || "0",
          scheduled_at: isoScheduled,
          status: "booked",
          prepayment_paid: prepaymentPaid,
          prepayment_amount: "0",
          payment_ref: prepaymentPaid ? "MANUAL-ADMIN" : "",
          notes: notes.trim(),
          created_at: new Date().toISOString(),
          updated_at: new Date().toISOString(),
        };
        onAppointmentCreated(created);
      } else {
        const created = await gatewayApi.createManualAppointment(tenantId, {
          service_id: chosenServiceId,
          patient_name: patientName.trim(),
          patient_phone: patientPhone.trim(),
          scheduled_at: isoScheduled,
          prepayment_paid: prepaymentPaid,
          notes: notes.trim(),
        });
        onAppointmentCreated(created);
      }
      setPatientName("");
      setPatientPhone("");
      setNotes("");
      setPrepaymentPaid(false);
      setModalOpen(false);
      onFeedback("نوبت جدید با موفقیت ثبت شد.");
    } catch (err) {
      onError(err instanceof Error ? err.message : "خطا در ثبت دستی نوبت");
    } finally {
      setCreating(false);
    }
  }

  return (
    <Card>
      <CardHeader className="flex flex-col gap-4 lg:flex-row lg:items-center lg:justify-between">
        <div>
          <CardTitle className="flex items-center gap-2">
            <ClipboardCheck className="h-5 w-5 text-primary" />
            برنامه هفتگی و مدیریت نوبت‌ها
          </CardTitle>
          <CardDescription>
            مشاهده برنامه هفتگی کلینیک، ثبت دستی نوبت توسط ادمین و تغییر وضعیت
            مراجعه
          </CardDescription>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <div className="flex rounded-lg border border-border bg-muted/40 p-1">
            <Button
              size="sm"
              variant={viewMode === "weekly" ? "primary" : "ghost"}
              onClick={() => setViewMode("weekly")}
            >
              <Calendar className="h-4 w-4" />
              جدول هفتگی
            </Button>
            <Button
              size="sm"
              variant={viewMode === "list" ? "primary" : "ghost"}
              onClick={() => setViewMode("list")}
            >
              <List className="h-4 w-4" />
              نمای لیست
            </Button>
          </div>

          <div className="w-40">
            <Select
              value={statusFilter}
              onChange={(e) => onChangeStatusFilter(e.target.value)}
            >
              <option value="">همه وضعیت‌ها</option>
              <option value="booked">رزروشده</option>
              <option value="completed">تکمیل‌شده</option>
              <option value="no_show">عدم حضور</option>
              <option value="cancelled">لغوشده</option>
            </Select>
          </div>

          <Button size="sm" onClick={() => openManualModalForDay()}>
            <CalendarPlus className="h-4 w-4" />
            ثبت دستی نوبت
          </Button>

          <Button size="sm" variant="outline" onClick={() => void onRefresh()}>
            <RefreshCw className="h-4 w-4" />
          </Button>
        </div>
      </CardHeader>

      <CardContent className="flex flex-col gap-4">
        {viewMode === "weekly" ? (
          <>
            {/* Week Navigation Bar */}
            <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-border bg-muted/30 px-4 py-2.5">
              <div className="flex items-center gap-2">
                <Button
                  size="sm"
                  variant="outline"
                  onClick={() => setWeekOffset((w) => w - 1)}
                >
                  <ChevronRight className="h-4 w-4" />
                  هفته قبل
                </Button>
                <Button
                  size="sm"
                  variant="ghost"
                  onClick={() => setWeekOffset(0)}
                >
                  هفته جاری
                </Button>
                <Button
                  size="sm"
                  variant="outline"
                  onClick={() => setWeekOffset((w) => w + 1)}
                >
                  هفته بعد
                  <ChevronLeft className="h-4 w-4" />
                </Button>
              </div>
              <span className="text-sm font-bold text-foreground">
                {weekDays[0].shortDate} تا {weekDays[6].shortDate}
              </span>
            </div>

            {/* 7-Day Persian Weekly Schedule Grid */}
            <div className="grid w-full min-w-0 grid-cols-1 gap-3 md:grid-cols-2 lg:grid-cols-7">
              {weekDays.map((day) => {
                const dayAppts = appointmentsByDay[day.key] || [];
                const isToday = day.key === todayKey;
                return (
                  <div
                    key={day.key}
                    className={`flex min-h-[240px] min-w-0 flex-col rounded-xl border p-3 ${
                      isToday
                        ? "border-primary bg-primary/5"
                        : "border-border bg-card"
                    }`}
                  >
                    <div className="mb-2.5 flex items-center justify-between border-b border-border pb-2">
                      <div>
                        <p className="text-sm font-bold text-foreground">
                          {day.label}
                        </p>
                        <p className="text-xs text-muted-foreground">
                          {day.shortDate}
                        </p>
                      </div>
                      <button
                        type="button"
                        title={`ثبت نوبت در ${day.label}`}
                        onClick={() => openManualModalForDay(day.key)}
                        className="rounded-md border border-border bg-background p-1 text-primary transition-colors hover:bg-primary hover:text-primary-foreground"
                      >
                        <Plus className="h-3.5 w-3.5" />
                      </button>
                    </div>

                    <div className="flex flex-1 flex-col gap-2">
                      {dayAppts.length === 0 ? (
                        <p className="py-6 text-center text-xs text-muted-foreground">
                          نوبتی ثبت نشده
                        </p>
                      ) : (
                        dayAppts.map((appt) => (
                          <div
                            key={appt.id}
                            className="flex flex-col gap-1.5 rounded-lg border border-border bg-background p-2.5 text-xs shadow-sm"
                          >
                            <div className="flex items-center justify-between gap-1">
                              <span className="font-mono font-bold text-primary">
                                {formatTimeOnly(appt.scheduled_at)}
                              </span>
                              <Badge variant={statusBadgeVariant(appt.status)}>
                                {translateLabel(appt.status)}
                              </Badge>
                            </div>
                            <p className="font-bold text-foreground">
                              {appt.patient_name}
                            </p>
                            <p className="text-muted-foreground">
                              {appt.service_title}
                            </p>
                            {appt.status === "booked" && (
                              <div className="mt-1 flex flex-wrap gap-1 border-t border-border/60 pt-1.5">
                                <button
                                  type="button"
                                  onClick={() =>
                                    void onUpdateStatus(appt.id, "completed")
                                  }
                                  className="rounded bg-success/15 px-1.5 py-0.5 text-[11px] font-semibold text-success hover:bg-success/25"
                                >
                                  تکمیل
                                </button>
                                <button
                                  type="button"
                                  onClick={() =>
                                    void onUpdateStatus(appt.id, "no_show")
                                  }
                                  className="rounded bg-warning/15 px-1.5 py-0.5 text-[11px] font-semibold text-warning hover:bg-warning/25"
                                >
                                  عدم حضور
                                </button>
                                <button
                                  type="button"
                                  onClick={() =>
                                    void onUpdateStatus(appt.id, "cancelled")
                                  }
                                  className="rounded bg-destructive/15 px-1.5 py-0.5 text-[11px] font-semibold text-destructive hover:bg-destructive/25"
                                >
                                  لغو
                                </button>
                              </div>
                            )}
                          </div>
                        ))
                      )}
                    </div>
                  </div>
                );
              })}
            </div>
          </>
        ) : (
          <div className="w-full overflow-x-auto">
            <table className="w-full text-right text-sm">
              <thead>
                <tr className="border-b border-border text-xs text-muted-foreground">
                  <th className="py-2.5 pl-4">مراجع</th>
                  <th className="py-2.5 pl-4">شماره تماس</th>
                  <th className="py-2.5 pl-4">خدمت</th>
                  <th className="py-2.5 pl-4">زمان نوبت</th>
                  <th className="py-2.5 pl-4">پیش‌پرداخت</th>
                  <th className="py-2.5 pl-4">وضعیت</th>
                  <th className="py-2.5">اقدامات</th>
                </tr>
              </thead>
              <tbody>
                {appointments.length === 0 ? (
                  <tr>
                    <td
                      colSpan={7}
                      className="py-6 text-center text-xs text-muted-foreground"
                    >
                      نوبتی با این فیلتر یافت نشد.
                    </td>
                  </tr>
                ) : (
                  appointments.map((appt) => (
                    <tr key={appt.id} className="border-b border-border/60">
                      <td className="py-3 pl-4 font-semibold text-foreground">
                        {appt.patient_name}
                      </td>
                      <td className="py-3 pl-4 font-mono text-xs" dir="ltr">
                        {appt.patient_phone}
                      </td>
                      <td className="py-3 pl-4 text-xs text-foreground">
                        {appt.service_title}
                      </td>
                      <td className="py-3 pl-4 text-xs text-muted-foreground">
                        {formatPersianDateTime(appt.scheduled_at)}
                      </td>
                      <td className="py-3 pl-4 text-xs">
                        {appt.prepayment_paid ? (
                          <Badge variant="success">
                            پرداخت‌شده ({appt.payment_ref || "OK"})
                          </Badge>
                        ) : (
                          <Badge variant="muted">ندارد</Badge>
                        )}
                      </td>
                      <td className="py-3 pl-4">
                        <Badge variant={statusBadgeVariant(appt.status)}>
                          {translateLabel(appt.status)}
                        </Badge>
                      </td>
                      <td className="py-3">
                        {appt.status === "booked" ? (
                          <div className="flex flex-wrap gap-1.5">
                            <Button
                              size="sm"
                              variant="primary"
                              onClick={() =>
                                void onUpdateStatus(appt.id, "completed")
                              }
                            >
                              <CheckCircle2 className="h-3.5 w-3.5" />
                              تکمیل نوبت
                            </Button>
                            <Button
                              size="sm"
                              variant="secondary"
                              onClick={() =>
                                void onUpdateStatus(appt.id, "no_show")
                              }
                            >
                              <UserX className="h-3.5 w-3.5" />
                              عدم حضور (تخفیف)
                            </Button>
                            <Button
                              size="sm"
                              variant="destructive"
                              onClick={() =>
                                void onUpdateStatus(appt.id, "cancelled")
                              }
                            >
                              <XCircle className="h-3.5 w-3.5" />
                              لغو
                            </Button>
                          </div>
                        ) : (
                          <span className="text-xs text-muted-foreground">
                            ثبت نهایی شده
                          </span>
                        )}
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        )}
      </CardContent>

      {/* Manual Appointment Creation Modal */}
      {modalOpen && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-background/80 p-4 backdrop-blur-sm"
          role="dialog"
          aria-modal="true"
          aria-labelledby="manual-appt-title"
          dir="rtl"
        >
          <div className="w-full max-w-md rounded-xl border border-border bg-card p-6 text-card-foreground shadow-xl">
            <div className="mb-4 flex items-center justify-between">
              <h2 id="manual-appt-title" className="text-lg font-bold text-foreground">
                ثبت دستی نوبت جدید
              </h2>
              <button
                type="button"
                onClick={() => setModalOpen(false)}
                aria-label="بستن"
                className="rounded-md p-1 text-muted-foreground hover:bg-muted hover:text-foreground"
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            <form onSubmit={handleManualCreate} className="flex flex-col gap-3">
              <div className="flex flex-col gap-1.5">
                <label className="text-xs font-semibold text-foreground">
                  خدمت
                </label>
                <Select
                  value={serviceId || services[0]?.id || ""}
                  onChange={(e) => setServiceId(e.target.value)}
                  required
                >
                  {services.length === 0 ? (
                    <option value="">خدمتی تعریف نشده است</option>
                  ) : (
                    services.map((srv) => (
                      <option key={srv.id} value={srv.id}>
                        {srv.title}
                      </option>
                    ))
                  )}
                </Select>
              </div>

              <div className="flex flex-col gap-1.5">
                <label className="text-xs font-semibold text-foreground">
                  نام و نام خانوادگی مراجع
                </label>
                <Input
                  placeholder="مثلاً مریم کریمی"
                  value={patientName}
                  onChange={(e) => setPatientName(e.target.value)}
                  required
                />
              </div>

              <div className="flex flex-col gap-1.5">
                <label className="text-xs font-semibold text-foreground">
                  شماره موبایل
                </label>
                <Input
                  dir="ltr"
                  placeholder="09123456789"
                  value={patientPhone}
                  onChange={(e) => setPatientPhone(e.target.value)}
                  required
                />
              </div>

              <div className="flex flex-col gap-1.5">
                <label className="text-xs font-semibold text-foreground">
                  تاریخ و ساعت نوبت
                </label>
                <Input
                  type="datetime-local"
                  dir="ltr"
                  value={scheduledAt}
                  onChange={(e) => setScheduledAt(e.target.value)}
                  required
                />
              </div>

              <div className="flex flex-col gap-1.5">
                <label className="text-xs font-semibold text-foreground">
                  یادداشت (اختیاری)
                </label>
                <Input
                  placeholder="توضیحات پذیرش..."
                  value={notes}
                  onChange={(e) => setNotes(e.target.value)}
                />
              </div>

              <label className="flex items-center gap-2 rounded-lg border border-border bg-muted/40 p-2.5 text-xs font-medium text-foreground">
                <input
                  type="checkbox"
                  checked={prepaymentPaid}
                  onChange={(e) => setPrepaymentPaid(e.target.checked)}
                />
                پیش‌پرداخت حضوری / کارت‌خوان دریافت شده است
              </label>

              <div className="mt-2 flex gap-2">
                <Button type="submit" className="flex-1" disabled={creating}>
                  {creating ? "در حال ثبت..." : "ثبت نوبت"}
                </Button>
                <Button
                  type="button"
                  variant="outline"
                  onClick={() => setModalOpen(false)}
                >
                  انصراف
                </Button>
              </div>
            </form>
          </div>
        </div>
      )}
    </Card>
  );
}
