import { useEffect, useState, type FormEvent } from "react";
import { CheckCircle2, Search, TicketCheck } from "lucide-react";
import { useTenant } from "../../context/TenantContext";
import { GatewayConnectionError, gatewayApi } from "../../lib/api";
import { DEMO_SCHEDULES, DEMO_TENANTS } from "../../lib/demoData";
import {
  formatPersianDateTime,
  translateLabel,
} from "../../lib/format";
import type { PublicFollowUpDetail } from "../../lib/types";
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

interface FollowUpPortalPageProps {
  initialToken?: string;
}

export function FollowUpPortalPage({ initialToken = "" }: FollowUpPortalPageProps) {
  const { isDemoMode } = useTenant();
  const [tokenInput, setTokenInput] = useState(initialToken || "ARIA9042K");
  const [detail, setDetail] = useState<PublicFollowUpDetail | null>(null);
  const [notes, setNotes] = useState("");
  const [revenue, setRevenue] = useState("850000");
  const [loading, setLoading] = useState(false);
  const [feedback, setFeedback] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  useEffect(() => {
    if (initialToken) {
      setTokenInput(initialToken);
      void lookupToken(initialToken);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [initialToken]);

  function applyDemoLookup(clean: string) {
    const match = DEMO_SCHEDULES.find((s) => s.token_code === clean);
    if (!match) {
      setDetail(null);
      setErrorMsg("یادآور با این کد پیگیری در حالت دمو یافت نشد. (کد نمونه: ARIA9042K)");
    } else {
      const tenant = DEMO_TENANTS.find((t) => t.id === match.tenant_id);
      setDetail({
        schedule_id: match.id,
        tenant_id: match.tenant_id,
        clinic_name: tenant?.name || "کلینیک آریا",
        patient_name: match.patient_name,
        rule_title: match.rule_title,
        category: "beauty",
        scheduled_for: match.scheduled_for,
        status: match.status,
        token_code: match.token_code,
        discount_code: match.discount_code,
        converted: match.status === "converted",
      });
    }
  }

  async function lookupToken(code: string) {
    const clean = code.trim().toUpperCase();
    if (!clean) return;
    setLoading(true);
    setErrorMsg(null);
    setFeedback(null);

    if (isDemoMode) {
      applyDemoLookup(clean);
      setLoading(false);
      return;
    }

    try {
      const res = await gatewayApi.getPublicFollowUp(clean);
      setDetail(res);
    } catch (err) {
      if (err instanceof GatewayConnectionError) {
        applyDemoLookup(clean);
      } else {
        setDetail(null);
        setErrorMsg(err instanceof Error ? err.message : "کد پیگیری معتبر نیست.");
      }
    } finally {
      setLoading(false);
    }
  }

  async function handleLookupSubmit(e: FormEvent) {
    e.preventDefault();
    await lookupToken(tokenInput);
  }

  async function handleConfirmReturn(e: FormEvent) {
    e.preventDefault();
    if (!detail) return;
    setErrorMsg(null);
    setFeedback(null);
    setLoading(true);

    try {
      if (isDemoMode) {
        setDetail({ ...detail, status: "converted", converted: true });
        setFeedback("درخواست بازگشت شما در حالت دمو با موفقیت ثبت و به کلینیک اعلام شد.");
      } else {
        const res = await gatewayApi.confirmPublicFollowUp(detail.token_code, {
          revenue_amount: revenue || "0",
          notes: notes.trim(),
        });
        setDetail({ ...detail, status: "converted", converted: true });
        setFeedback(res.detail || "تایید بازگشت شما با موفقیت ثبت شد.");
      }
    } catch (err) {
      if (err instanceof GatewayConnectionError) {
        setDetail({ ...detail, status: "converted", converted: true });
        setFeedback("درخواست بازگشت شما در حالت دمو با موفقیت ثبت و به کلینیک اعلام شد.");
      } else {
        setErrorMsg(err instanceof Error ? err.message : "خطا در ثبت تایید بازگشت");
      }
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="mx-auto flex max-w-2xl flex-col gap-6">
      <div>
        <h1 className="text-2xl font-extrabold text-foreground">
          پورتال عمومی تایید یادآور و رزرو بازگشت
        </h1>
        <p className="text-sm text-muted-foreground">
          مراجعه‌کنندگان بدون نیاز به ورود به پنل ادمین می‌توانند با کد پیگیری (`token_code`) نوبت یادآور خود را مشاهده و تایید کنند.
        </p>
      </div>

      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <Search className="h-4 w-4 text-primary" />
            جستجو با کد پیگیری اختصاصی
          </CardTitle>
          <CardDescription>
            کد پیگیری ارسال‌شده در پیامک یادآور را وارد کنید (نمونه دمو: ARIA9042K)
          </CardDescription>
        </CardHeader>
        <CardContent>
          <form onSubmit={handleLookupSubmit} className="flex flex-col gap-3 sm:flex-row">
            <Input
              placeholder="کد پیگیری (مثلاً ARIA9042K)"
              value={tokenInput}
              onChange={(e) => setTokenInput(e.target.value)}
              dir="ltr"
              required
            />
            <Button type="submit" disabled={loading}>
              بررسی کد پیگیری
            </Button>
          </form>
        </CardContent>
      </Card>

      {errorMsg && (
        <div className="rounded-xl border border-destructive/40 bg-destructive/10 p-4 text-sm text-destructive">
          {errorMsg}
        </div>
      )}

      {feedback && (
        <div className="rounded-xl border border-success/40 bg-success/10 p-4 text-sm text-foreground">
          {feedback}
        </div>
      )}

      {detail && (
        <Card>
          <CardHeader>
            <div className="flex items-center justify-between gap-2">
              <CardTitle className="flex items-center gap-2">
                <TicketCheck className="h-5 w-5 text-primary" />
                {detail.clinic_name}
              </CardTitle>
              <Badge variant={statusBadgeVariant(detail.status)}>
                {translateLabel(detail.status)}
              </Badge>
            </div>
            <CardDescription>{detail.rule_title}</CardDescription>
          </CardHeader>
          <CardContent className="flex flex-col gap-4">
            <div className="grid grid-cols-1 gap-3 rounded-lg border border-border bg-muted/30 p-4 text-sm sm:grid-cols-2">
              <div>
                <p className="text-xs text-muted-foreground">نام مراجعه‌کننده</p>
                <p className="font-semibold text-foreground">{detail.patient_name}</p>
              </div>
              <div>
                <p className="text-xs text-muted-foreground">موعد پیشنهادی</p>
                <p className="font-semibold text-foreground">
                  {formatPersianDateTime(detail.scheduled_for)}
                </p>
              </div>
              <div>
                <p className="text-xs text-muted-foreground">کد پیگیری</p>
                <p className="font-mono font-semibold text-primary">{detail.token_code}</p>
              </div>
              <div>
                <p className="text-xs text-muted-foreground">کد تخفیف مراجعه</p>
                <p className="font-mono font-semibold text-foreground">
                  {detail.discount_code || "—"}
                </p>
              </div>
            </div>

            {detail.converted ? (
              <div className="flex items-center gap-2 rounded-lg border border-success/40 bg-success/10 p-3 text-sm font-medium text-foreground">
                <CheckCircle2 className="h-5 w-5 text-success" />
                بازگشت شما قبلاً تایید و ثبت شده است. منتظر دیدار شما هستیم!
              </div>
            ) : (
              <form onSubmit={handleConfirmReturn} className="flex flex-col gap-3">
                <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                  <Input
                    type="number"
                    min={0}
                    placeholder="برآورد ارزش مراجعه (تومان)"
                    value={revenue}
                    onChange={(e) => setRevenue(e.target.value)}
                  />
                  <Input
                    placeholder="یادداشت یا ساعت پیشنهادی مراجعه"
                    value={notes}
                    onChange={(e) => setNotes(e.target.value)}
                  />
                </div>
                <Button type="submit" disabled={loading}>
                  <CheckCircle2 className="h-4 w-4" />
                  تایید و ثبت درخواست بازگشت
                </Button>
              </form>
            )}
          </CardContent>
        </Card>
      )}
    </div>
  );
}
