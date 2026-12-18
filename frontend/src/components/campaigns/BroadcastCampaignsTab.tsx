import { FormEvent, useEffect, useMemo, useState } from "react";
import { AlertTriangle, Megaphone, Send, Users } from "lucide-react";
import { gatewayApi } from "../../lib/api";
import { formatPersianDateTime, formatPersianNumber } from "../../lib/format";
import type { BroadcastCampaign, CampaignAudiencePreview } from "../../lib/types";
import { Badge } from "../ui/Badge";
import { Button } from "../ui/Button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "../ui/Card";
import { Input } from "../ui/Input";

interface BroadcastCampaignsTabProps {
  tenantId: string;
  tenantName?: string;
  onCampaignSent?: () => void;
}

const DEFAULT_TEMPLATE =
  "سلام {patient_name} عزیز، به مناسبت کمپین ویژه {clinic_name} از {discount_percent}% تخفیف با کد {discount_code} تا {expires_at} بهره‌مند شوید. رزرو آنلاین: /book";

export function BroadcastCampaignsTab({
  tenantId,
  tenantName = "کلینیک شما",
  onCampaignSent,
}: BroadcastCampaignsTabProps) {
  const [preview, setPreview] = useState<CampaignAudiencePreview | null>(null);
  const [campaigns, setCampaigns] = useState<BroadcastCampaign[]>([]);
  const [loading, setLoading] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [successMsg, setSuccessMsg] = useState<string | null>(null);

  const [title, setTitle] = useState("");
  const [discountPercent, setDiscountPercent] = useState("20");
  const [discountCode, setDiscountCode] = useState("");
  const [durationDays, setDurationDays] = useState("7");
  const [messageTemplate, setMessageTemplate] = useState(DEFAULT_TEMPLATE);

  async function loadData() {
    setLoading(true);
    setError(null);
    try {
      const [previewRes, listRes] = await Promise.all([
        gatewayApi.getCampaignAudiencePreview(tenantId),
        gatewayApi.listCampaigns(tenantId),
      ]);
      setPreview(previewRes);
      setCampaigns(listRes);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "خطا در بارگذاری اطلاعات کمپین‌ها."
      );
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void loadData();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [tenantId]);

  const liveSmsPreview = useMemo(() => {
    const code = discountCode.trim().toUpperCase() || "OFF20XXXX";
    const pct = discountPercent.trim() || "20";
    const days = Number(durationDays) || 7;
    const expiryDate = new Date(Date.now() + days * 24 * 60 * 60 * 1000);
    const expiryFa = expiryDate.toLocaleDateString("fa-IR");
    return messageTemplate
      .replace(/\{patient_name\}/g, "سارا محمدی")
      .replace(/\{clinic_name\}/g, tenantName)
      .replace(/\{discount_percent\}/g, pct)
      .replace(/\{discount_code\}/g, code)
      .replace(/\{expires_at\}/g, expiryFa);
  }, [discountCode, discountPercent, durationDays, messageTemplate, tenantName]);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    if (!title.trim()) {
      setError("لطفاً عنوان کمپین را وارد کنید.");
      return;
    }
    const pct = Number(discountPercent);
    if (!Number.isFinite(pct) || pct < 1 || pct > 90) {
      setError("درصد تخفیف باید بین ۱ تا ۹۰ باشد.");
      return;
    }

    setSubmitting(true);
    setError(null);
    setSuccessMsg(null);
    try {
      const created = await gatewayApi.createCampaign(tenantId, {
        title: title.trim(),
        discount_percent: pct,
        discount_code: discountCode.trim().toUpperCase() || undefined,
        duration_days: Number(durationDays) || 7,
        message_template: messageTemplate.trim() || DEFAULT_TEMPLATE,
      });
      setSuccessMsg(
        `کمپین «${created.title}» با کد ${created.discount_code} برای ${formatPersianNumber(
          created.target_count
        )} مراجعه‌کننده فعال ارسال شد.`
      );
      setTitle("");
      setDiscountCode("");
      await loadData();
      onCampaignSent?.();
    } catch (err) {
      setError(err instanceof Error ? err.message : "خطا در ارسال کمپین همگانی.");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="space-y-6">
      {error ? (
        <div className="rounded-xl border border-destructive/30 bg-destructive/10 px-4 py-3 text-sm text-destructive">
          {error}
        </div>
      ) : null}
      {successMsg ? (
        <div className="rounded-xl border border-success/30 bg-success/10 px-4 py-3 text-sm text-success">
          {successMsg}
        </div>
      ) : null}

      {/* Audience Preview Card */}
      <Card>
        <CardHeader>
          <CardTitle>پیش‌نمایش مخاطبان کمپین همگانی</CardTitle>
          <CardDescription>
            ارسال پیامک تخفیف برای تمام مراجعه‌کنندگان فعال کلینیک (افراد لغوکرده به‌طور خودکار حذف می‌شوند)
          </CardDescription>
        </CardHeader>
        <CardContent>
          {loading && !preview ? (
            <div className="grid gap-4 sm:grid-cols-3">
              <div className="h-20 animate-pulse rounded-xl bg-muted" />
              <div className="h-20 animate-pulse rounded-xl bg-muted" />
              <div className="h-20 animate-pulse rounded-xl bg-muted" />
            </div>
          ) : preview ? (
            <div className="space-y-4">
              <div className="grid gap-4 sm:grid-cols-3">
                <div className="rounded-xl border border-border bg-muted/40 p-4">
                  <div className="flex items-center justify-between text-xs text-muted-foreground">
                    <span>کل مراجعه‌کنندگان ثبت‌شده</span>
                    <Users className="h-4 w-4" />
                  </div>
                  <p className="mt-2 text-2xl font-bold text-foreground">
                    {formatPersianNumber(preview.total_customers)} نفر
                  </p>
                </div>
                <div className="rounded-xl border border-success/30 bg-success/10 p-4">
                  <div className="flex items-center justify-between text-xs text-success">
                    <span>مخاطبان واجد شرایط ارسال</span>
                    <Megaphone className="h-4 w-4" />
                  </div>
                  <p className="mt-2 text-2xl font-bold text-success">
                    {formatPersianNumber(preview.active_customers)} نفر
                  </p>
                </div>
                <div className="rounded-xl border border-border bg-muted/40 p-4">
                  <div className="flex items-center justify-between text-xs text-muted-foreground">
                    <span>حذف‌شده (لغو پیامک)</span>
                  </div>
                  <p className="mt-2 text-2xl font-bold text-foreground">
                    {formatPersianNumber(preview.opted_out_customers)} نفر
                  </p>
                </div>
              </div>

              {preview.recent_campaign_warning ? (
                <div className="flex items-start gap-3 rounded-xl border border-warning/40 bg-warning/10 p-4 text-sm text-warning">
                  <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0" />
                  <div>
                    <p className="font-semibold">
                      هشدار: در ۷ روز گذشته یک کمپین همگانی ارسال شده است
                    </p>
                    <p className="mt-1 text-xs opacity-90">
                      آخرین ارسال:{" "}
                      {preview.last_campaign_sent_at
                        ? formatPersianDateTime(preview.last_campaign_sent_at)
                        : "اخیراً"}
                      . ارسال مکرر پیامک ممکن است باعث لغو دریافت پیامک توسط مراجعه‌کنندگان شود.
                    </p>
                  </div>
                </div>
              ) : null}
            </div>
          ) : null}
        </CardContent>
      </Card>

      {/* Create & Send Form + Live Preview */}
      <div className="grid gap-6 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <CardHeader>
            <CardTitle>ساخت و ارسال کمپین تخفیف جدید</CardTitle>
            <CardDescription>
              برای پر کردن زمان‌های خلوت کلینیک، کد تخفیف همگانی بسازید
            </CardDescription>
          </CardHeader>
          <CardContent>
            <form onSubmit={handleSubmit} className="space-y-4">
              <div className="grid gap-4 sm:grid-cols-2">
                <div className="flex flex-col gap-1.5">
                  <label className="text-xs font-semibold text-foreground">
                    عنوان کمپین
                  </label>
                  <Input
                    placeholder="مثلاً تخفیف ویژه آخر هفته"
                    value={title}
                    onChange={(e) => setTitle(e.target.value)}
                    required
                  />
                </div>
                <div className="flex flex-col gap-1.5">
                  <label className="text-xs font-semibold text-foreground">
                    درصد تخفیف (۱ تا ۹۰)
                  </label>
                  <Input
                    type="number"
                    min={1}
                    max={90}
                    value={discountPercent}
                    onChange={(e) => setDiscountPercent(e.target.value)}
                    required
                  />
                </div>
                <div className="flex flex-col gap-1.5">
                  <label className="text-xs font-semibold text-foreground">
                    کد تخفیف اختصاصی (اختیاری)
                  </label>
                  <Input
                    placeholder="در صورت خالی بودن خودکار ساخته می‌شود"
                    value={discountCode}
                    onChange={(e) => setDiscountCode(e.target.value.toUpperCase())}
                    dir="ltr"
                  />
                </div>
                <div className="flex flex-col gap-1.5">
                  <label className="text-xs font-semibold text-foreground">
                    مدت اعتبار کد تخفیف (روز)
                  </label>
                  <Input
                    type="number"
                    min={1}
                    max={90}
                    value={durationDays}
                    onChange={(e) => setDurationDays(e.target.value)}
                    required
                  />
                </div>
              </div>

              <div className="flex flex-col gap-1.5">
                <label className="text-xs font-semibold text-foreground">
                  متن پیامک قابل ویرایش
                </label>
                <textarea
                  rows={4}
                  value={messageTemplate}
                  onChange={(e) => setMessageTemplate(e.target.value)}
                  required
                  className="w-full rounded-lg border border-input bg-background px-3 py-2 text-sm text-foreground placeholder:text-muted-foreground focus:outline-none focus:ring-2 focus:ring-ring"
                />
                <p className="text-xs text-muted-foreground">
                  متغیرهای مجاز: {"{patient_name}"}، {"{clinic_name}"}، {"{discount_percent}"}،{" "}
                  {"{discount_code}"}، {"{expires_at}"}
                </p>
              </div>

              <div className="flex items-center justify-end gap-3">
                <Button
                  type="submit"
                  disabled={submitting || (preview?.active_customers ?? 0) === 0}
                >
                  <Send className="h-4 w-4" />
                  {submitting
                    ? "در حال ارسال..."
                    : `ارسال کمپین به ${formatPersianNumber(preview?.active_customers ?? 0)} نفر`}
                </Button>
              </div>
            </form>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>پیش‌نمایش پیامک ارسالی</CardTitle>
            <CardDescription>
              نمونه متنی که روی گوشی مراجعه‌کننده نمایش داده می‌شود
            </CardDescription>
          </CardHeader>
          <CardContent>
            <div className="rounded-2xl border border-border bg-muted/50 p-4 text-sm leading-7 text-foreground">
              <p className="whitespace-pre-wrap break-words">{liveSmsPreview}</p>
              <p className="mt-3 border-t border-border pt-2 text-xs text-muted-foreground">
                لغو پیامک: لینک اختصاصی لغو دریافت پیامک به‌صورت خودکار به انتهای پیامک اضافه می‌شود.
              </p>
            </div>
          </CardContent>
        </Card>
      </div>

      {/* Campaigns History Table */}
      <Card>
        <CardHeader>
          <CardTitle>تاریخچه کمپین‌های تخفیف</CardTitle>
          <CardDescription>
            گزارش تعداد ارسال، افراد حذف‌شده و نوبت‌های رزروشده با هر کد تخفیف
          </CardDescription>
        </CardHeader>
        <CardContent>
          <div className="w-full overflow-x-auto">
            <table className="w-full min-w-[720px] text-right text-sm">
              <thead>
                <tr className="border-b border-border text-xs text-muted-foreground">
                  <th className="py-3 font-medium">عنوان کمپین</th>
                  <th className="py-3 font-medium">کد تخفیف</th>
                  <th className="py-3 font-medium">تخفیف</th>
                  <th className="py-3 font-medium">ارسال‌شده</th>
                  <th className="py-3 font-medium">حذف‌شده (لغو پیامک)</th>
                  <th className="py-3 font-medium">رزرو با کد</th>
                  <th className="py-3 font-medium">انقضا</th>
                  <th className="py-3 font-medium">وضعیت</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border">
                {campaigns.length === 0 ? (
                  <tr>
                    <td
                      colSpan={8}
                      className="py-8 text-center text-sm text-muted-foreground"
                    >
                      هنوز کمپینی ارسال نشده است.
                    </td>
                  </tr>
                ) : (
                  campaigns.map((camp) => (
                    <tr key={camp.id} className="hover:bg-muted/30">
                      <td className="py-3 font-medium text-foreground">
                        {camp.title}
                      </td>
                      <td className="py-3 font-mono text-xs text-primary" dir="ltr">
                        {camp.discount_code}
                      </td>
                      <td className="py-3">{formatPersianNumber(camp.discount_percent)}٪</td>
                      <td className="py-3">{formatPersianNumber(camp.target_count)} نفر</td>
                      <td className="py-3 text-muted-foreground">
                        {formatPersianNumber(camp.excluded_opted_out_count)} نفر
                      </td>
                      <td className="py-3 font-semibold text-success">
                        {formatPersianNumber(camp.bookings_count)} نوبت
                      </td>
                      <td className="py-3 text-xs text-muted-foreground">
                        {formatPersianDateTime(camp.expires_at)}
                      </td>
                      <td className="py-3">
                        <Badge
                          variant={
                            camp.status === "sent" || camp.status === "completed"
                              ? "success"
                              : "muted"
                          }
                        >
                          {camp.status === "sent"
                            ? "ارسال‌شده"
                            : camp.status === "completed"
                            ? "تکمیل‌شده"
                            : "پیش‌نویس"}
                        </Badge>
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
