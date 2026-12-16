import { useCallback, useEffect, useState, type FormEvent } from "react";
import {
  Building2,
  CalendarPlus,
  CheckCircle2,
  Clock,
  CreditCard,
  Sparkles,
} from "lucide-react";
import { useAuth } from "../../context/AuthContext";
import { useTenant } from "../../context/TenantContext";
import { GatewayConnectionError, gatewayApi } from "../../lib/api";
import { DEMO_PUBLIC_TENANTS, DEMO_SERVICES } from "../../lib/demoData";
import {
  formatCurrencyToman,
  formatPersianNumber,
  translateLabel,
} from "../../lib/format";
import { navigate } from "../../lib/router";
import type { Appointment, PublicTenant, ServiceItem } from "../../lib/types";
import { FakePaymentModal } from "../../components/payments/FakePaymentModal";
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

export function BookAppointmentPage() {
  const { user } = useAuth();
  const { isDemoMode } = useTenant();

  const [clinics, setClinics] = useState<PublicTenant[]>([]);
  const [selectedClinic, setSelectedClinic] = useState<PublicTenant | null>(null);
  const [services, setServices] = useState<ServiceItem[]>([]);
  const [selectedService, setSelectedService] = useState<ServiceItem | null>(null);

  const [patientName, setPatientName] = useState(user?.full_name || "");
  const [patientPhone, setPatientPhone] = useState(user?.phone || "");
  const [scheduledAt, setScheduledAt] = useState(() => {
    const tomorrow = new Date(Date.now() + 24 * 3600 * 1000);
    tomorrow.setMinutes(0, 0, 0);
    return tomorrow.toISOString().slice(0, 16);
  });
  const [notes, setNotes] = useState("");

  const [loadingClinics, setLoadingClinics] = useState(true);
  const [loadingServices, setLoadingServices] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [paymentModalOpen, setPaymentModalOpen] = useState(false);

  const [bookedAppt, setBookedAppt] = useState<Appointment | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  useEffect(() => {
    if (user?.full_name && !patientName) setPatientName(user.full_name);
    if (user?.phone && !patientPhone) setPatientPhone(user.phone);
  }, [user, patientName, patientPhone]);

  const loadClinics = useCallback(async () => {
    setLoadingClinics(true);
    setErrorMsg(null);
    if (isDemoMode) {
      setClinics(DEMO_PUBLIC_TENANTS);
      setSelectedClinic((prev) => prev || DEMO_PUBLIC_TENANTS[0]);
      setLoadingClinics(false);
      return;
    }
    try {
      const res = await gatewayApi.listPublicTenants();
      setClinics(res.results);
      if (res.results.length > 0) {
        setSelectedClinic((prev) => prev || res.results[0]);
      }
    } catch (err) {
      if (err instanceof GatewayConnectionError) {
        setClinics(DEMO_PUBLIC_TENANTS);
        setSelectedClinic(DEMO_PUBLIC_TENANTS[0]);
      } else {
        setErrorMsg(
          err instanceof Error ? err.message : "خطا در دریافت فهرست کلینیک‌ها"
        );
      }
    } finally {
      setLoadingClinics(false);
    }
  }, [isDemoMode]);

  useEffect(() => {
    void loadClinics();
  }, [loadClinics]);

  useEffect(() => {
    if (!selectedClinic) {
      setServices([]);
      setSelectedService(null);
      return;
    }
    let cancelled = false;
    async function loadTenantServices(tenantId: string) {
      setLoadingServices(true);
      if (isDemoMode) {
        const list = DEMO_SERVICES.filter(
          (s) => s.tenant_id === tenantId && s.is_active
        );
        if (!cancelled) {
          setServices(list);
          setSelectedService(list[0] || null);
          setLoadingServices(false);
        }
        return;
      }
      try {
        const res = await gatewayApi.listPublicTenantServices(tenantId);
        if (!cancelled) {
          setServices(res.results);
          setSelectedService(res.results[0] || null);
        }
      } catch (err) {
        if (!cancelled) {
          if (err instanceof GatewayConnectionError) {
            const list = DEMO_SERVICES.filter(
              (s) => s.tenant_id === tenantId && s.is_active
            );
            setServices(list);
            setSelectedService(list[0] || null);
          } else {
            setErrorMsg(
              err instanceof Error ? err.message : "خطا در دریافت خدمات کلینیک"
            );
          }
        }
      } finally {
        if (!cancelled) setLoadingServices(false);
      }
    }
    void loadTenantServices(selectedClinic.tenant_id);
    return () => {
      cancelled = true;
    };
  }, [selectedClinic, isDemoMode]);

  async function finalizeBooking(prepaymentPaid: boolean, paymentRef: string) {
    if (!selectedClinic || !selectedService) return;
    setSubmitting(true);
    setErrorMsg(null);
    const isoScheduled = new Date(scheduledAt).toISOString();

    try {
      if (isDemoMode) {
        const created: Appointment = {
          id: `appt-${Date.now()}`,
          tenant_id: selectedClinic.tenant_id,
          patient_phone: patientPhone.trim(),
          patient_name: patientName.trim(),
          service: selectedService.id,
          service_title: selectedService.title,
          service_price: selectedService.price,
          scheduled_at: isoScheduled,
          status: "booked",
          prepayment_paid: prepaymentPaid,
          prepayment_amount: prepaymentPaid
            ? selectedClinic.prepayment_amount
            : "0",
          payment_ref: paymentRef,
          notes,
          created_at: new Date().toISOString(),
          updated_at: new Date().toISOString(),
        };
        setBookedAppt(created);
        return;
      }

      const appt = await gatewayApi.bookAppointment({
        tenant_id: selectedClinic.tenant_id,
        service_id: selectedService.id,
        scheduled_at: isoScheduled,
        patient_phone: patientPhone.trim(),
        patient_name: patientName.trim(),
        prepayment_paid: prepaymentPaid,
        payment_ref: paymentRef,
        notes,
      });
      setBookedAppt(appt);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "خطا در ثبت نهایی نوبت");
    } finally {
      setSubmitting(false);
    }
  }

  function handleBookingSubmit(e: FormEvent) {
    e.preventDefault();
    setErrorMsg(null);
    if (!selectedClinic || !selectedService) {
      setErrorMsg("لطفاً کلینیک و خدمت مورد نظر را انتخاب کنید.");
      return;
    }
    if (!patientName.trim() || !patientPhone.trim()) {
      setErrorMsg("نام کامل و شماره تماس مراجع الزامی است.");
      return;
    }
    if (selectedClinic.requires_prepayment) {
      setPaymentModalOpen(true);
      return;
    }
    void finalizeBooking(false, "");
  }

  return (
    <div className="flex flex-col gap-6">
      <div>
        <h1 className="text-2xl font-extrabold text-foreground">
          رزرو آنلاین نوبت خدمات کلینیکی
        </h1>
        <p className="mt-1 text-sm text-muted-foreground">
          سازمان و خدمت مورد نظر را انتخاب کنید. در صورت نیاز به پیش‌پرداخت، درگاه
          پرداخت پیش از ثبت نهایی باز می‌شود.
        </p>
      </div>

      {bookedAppt ? (
        <Card className="border-success/40">
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-success">
              <CheckCircle2 className="h-5 w-5" />
              نوبت شما با موفقیت ثبت شد!
            </CardTitle>
            <CardDescription>
              جزئیات نوبت در بخش «رزروهای من» نیز قابل مشاهده و پیگیری است.
            </CardDescription>
          </CardHeader>
          <CardContent className="flex flex-col gap-4">
            <div className="grid grid-cols-1 gap-3 rounded-xl border border-border bg-muted/40 p-4 text-sm sm:grid-cols-2">
              <div>
                <span className="text-muted-foreground">خدمت: </span>
                <span className="font-bold text-foreground">
                  {bookedAppt.service_title}
                </span>
              </div>
              <div>
                <span className="text-muted-foreground">وضعیت پیش‌پرداخت: </span>
                {bookedAppt.prepayment_paid ? (
                  <Badge variant="success">
                    پرداخت‌شده ({bookedAppt.payment_ref})
                  </Badge>
                ) : (
                  <Badge variant="muted">بدون پیش‌پرداخت</Badge>
                )}
              </div>
            </div>
            <div className="flex flex-wrap gap-2">
              <Button onClick={() => navigate("/my-bookings")}>
                مشاهده در رزروهای من
              </Button>
              <Button variant="outline" onClick={() => setBookedAppt(null)}>
                ثبت نوبت جدید
              </Button>
            </div>
          </CardContent>
        </Card>
      ) : (
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
          {/* Step 1: Select Clinic & Service */}
          <div className="flex flex-col gap-4 lg:col-span-2">
            <Card>
              <CardHeader>
                <CardTitle className="flex items-center gap-2 text-base">
                  <Building2 className="h-4 w-4 text-primary" />
                  ۱. انتخاب کلینیک / مرکز فعال
                </CardTitle>
              </CardHeader>
              <CardContent>
                {loadingClinics ? (
                  <div className="h-24 animate-pulse rounded-xl bg-muted" />
                ) : clinics.length === 0 ? (
                  <p className="text-xs text-muted-foreground">
                    در حال حاضر سازمانی برای رزرو ثبت نشده است.
                  </p>
                ) : (
                  <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                    {clinics.map((clinic) => {
                      const active =
                        selectedClinic?.tenant_id === clinic.tenant_id;
                      return (
                        <button
                          key={clinic.tenant_id}
                          type="button"
                          onClick={() => setSelectedClinic(clinic)}
                          className={`flex flex-col gap-2 rounded-xl border p-4 text-right transition-all duration-200 ${
                            active
                              ? "border-primary bg-primary/10 shadow-sm"
                              : "border-border bg-card hover:bg-muted/40"
                          }`}
                        >
                          <div className="flex items-center justify-between gap-2">
                            <span className="font-bold text-foreground">
                              {clinic.tenant_name}
                            </span>
                            <Badge variant={active ? "primary" : "muted"}>
                              {translateLabel(clinic.business_category || "clinic")}
                            </Badge>
                          </div>
                          <div className="text-xs text-muted-foreground">
                            {clinic.requires_prepayment ? (
                              <span className="font-semibold text-primary">
                                پیش‌پرداخت:{" "}
                                {formatCurrencyToman(clinic.prepayment_amount)}
                              </span>
                            ) : (
                              <span>رزرو بدون نیاز به پیش‌پرداخت</span>
                            )}
                          </div>
                        </button>
                      );
                    })}
                  </div>
                )}
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <CardTitle className="flex items-center gap-2 text-base">
                  <Sparkles className="h-4 w-4 text-primary" />
                  ۲. انتخاب خدمت
                </CardTitle>
              </CardHeader>
              <CardContent>
                {loadingServices ? (
                  <div className="h-24 animate-pulse rounded-xl bg-muted" />
                ) : services.length === 0 ? (
                  <p className="text-xs text-muted-foreground">
                    برای این سازمان هنوز خدمتی تعریف نشده است.
                  </p>
                ) : (
                  <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                    {services.map((srv) => {
                      const active = selectedService?.id === srv.id;
                      return (
                        <button
                          key={srv.id}
                          type="button"
                          onClick={() => setSelectedService(srv)}
                          className={`flex flex-col gap-1.5 rounded-xl border p-4 text-right transition-all duration-200 ${
                            active
                              ? "border-primary bg-primary/10 shadow-sm"
                              : "border-border bg-card hover:bg-muted/40"
                          }`}
                        >
                          <span className="font-bold text-foreground">
                            {srv.title}
                          </span>
                          <div className="flex items-center justify-between text-xs text-muted-foreground">
                            <span className="flex items-center gap-1">
                              <Clock className="h-3.5 w-3.5" />
                              {formatPersianNumber(srv.duration_minutes)} دقیقه
                            </span>
                            <span className="font-semibold text-foreground">
                              {formatCurrencyToman(srv.price)}
                            </span>
                          </div>
                        </button>
                      );
                    })}
                  </div>
                )}
              </CardContent>
            </Card>
          </div>

          {/* Step 2: Schedule & Confirm Form */}
          <Card>
            <CardHeader>
              <CardTitle className="flex items-center gap-2 text-base">
                <CalendarPlus className="h-4 w-4 text-primary" />
                ۳. زمان مراجعه و ثبت نهایی
              </CardTitle>
              <CardDescription>
                مشخصات مراجع و تاریخ/ساعت پیشنهادی خود را ثبت کنید
              </CardDescription>
            </CardHeader>
            <CardContent>
              <form onSubmit={handleBookingSubmit} className="flex flex-col gap-3">
                <div className="flex flex-col gap-1.5">
                  <label className="text-xs font-semibold text-foreground">
                    نام و نام خانوادگی مراجع
                  </label>
                  <Input
                    placeholder="نام کامل"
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
                    توضیحات (اختیاری)
                  </label>
                  <Input
                    placeholder="توضیح تکمیلی برای پذیرش..."
                    value={notes}
                    onChange={(e) => setNotes(e.target.value)}
                  />
                </div>

                {selectedClinic?.requires_prepayment && (
                  <div className="flex items-center gap-2 rounded-lg border border-primary/30 bg-primary/10 px-3 py-2 text-xs text-primary">
                    <CreditCard className="h-4 w-4 shrink-0" />
                    <span>
                      این کلینیک نیازمند پیش‌پرداخت{" "}
                      {formatCurrencyToman(selectedClinic.prepayment_amount)} است.
                    </span>
                  </div>
                )}

                {errorMsg && (
                  <div className="rounded-lg border border-destructive/30 bg-destructive/10 px-3 py-2 text-xs text-destructive">
                    {errorMsg}
                  </div>
                )}

                <Button
                  type="submit"
                  disabled={submitting || !selectedClinic || !selectedService}
                >
                  {selectedClinic?.requires_prepayment
                    ? "پرداخت پیش‌پرداخت و ثبت نوبت"
                    : submitting
                      ? "در حال ثبت..."
                      : "ثبت نهایی نوبت"}
                </Button>
              </form>
            </CardContent>
          </Card>
        </div>
      )}

      {/* Prepayment Fake Payment Modal */}
      {selectedClinic && (
        <FakePaymentModal
          open={paymentModalOpen}
          title="پرداخت پیش‌پرداخت رزرو نوبت"
          description={`برای نهایی کردن نوبت «${selectedService?.title || ""}»، مبلغ پیش‌پرداخت کلینیک را تایید کنید.`}
          tenantId={selectedClinic.tenant_id}
          tenantName={selectedClinic.tenant_name}
          amount={selectedClinic.prepayment_amount}
          transactionType="appointment_prepayment"
          referenceId={selectedService?.id}
          isDemoMode={isDemoMode}
          onSuccess={(res) => {
            setPaymentModalOpen(false);
            void finalizeBooking(true, res.gatewayRef);
          }}
          onFailure={(msg) => setErrorMsg(msg)}
          onClose={() => setPaymentModalOpen(false)}
        />
      )}
    </div>
  );
}
