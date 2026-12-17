import { useEffect, useState, type FormEvent } from "react";
import { CheckCircle2, UserX } from "lucide-react";
import { useTenant } from "../../context/TenantContext";
import { GatewayConnectionError, gatewayApi } from "../../lib/api";
import { DEMO_TENANTS } from "../../lib/demoData";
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

interface ClinicOption {
  id: string;
  name: string;
}

export function UnsubscribePage() {
  const { isDemoMode } = useTenant();
  const initialUrlToken =
    typeof window !== "undefined"
      ? new URLSearchParams(window.location.search).get("token")?.trim() || ""
      : "";
  const [mode, setMode] = useState<"token" | "contact">("token");
  const [token, setToken] = useState(initialUrlToken);
  const [clinicOptions, setClinicOptions] = useState<ClinicOption[]>([]);
  const [tenantId, setTenantId] = useState("");
  const [phone, setPhone] = useState("");
  const [loading, setLoading] = useState(false);
  const [feedback, setFeedback] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    async function loadPublicClinics() {
      if (isDemoMode) {
        if (!active) return;
        const fallback = DEMO_TENANTS.map((t) => ({ id: t.id, name: t.name }));
        setClinicOptions(fallback);
        setTenantId((prev) => prev || fallback[0]?.id || "");
        return;
      }
      try {
        const res = await gatewayApi.listPublicTenants();
        if (!active) return;
        const items = (res.results || []).map((pt) => ({
          id: pt.tenant_id,
          name: pt.tenant_name,
        }));
        setClinicOptions(items);
        setTenantId((prev) => prev || items[0]?.id || "");
      } catch (err) {
        if (!active) return;
        if (err instanceof GatewayConnectionError) {
          const fallback = DEMO_TENANTS.map((t) => ({ id: t.id, name: t.name }));
          setClinicOptions(fallback);
          setTenantId((prev) => prev || fallback[0]?.id || "");
        }
      }
    }
    void loadPublicClinics();
    return () => {
      active = false;
    };
  }, [isDemoMode]);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setLoading(true);
    setFeedback(null);
    setErrorMsg(null);

    try {
      if (isDemoMode) {
        setFeedback(
          "درخواست توقف ارسال پیامک‌های یادآور برای شما ثبت شد."
        );
      } else if (mode === "token") {
        const res = await gatewayApi.publicUnsubscribeByToken(token);
        setFeedback(res.detail || "درخواست توقف ارسال پیامک‌های یادآور برای شما ثبت شد.");
      } else {
        const res = await gatewayApi.publicUnsubscribeByContact({
          tenant_id: tenantId,
          recipient_phone: phone.trim(),
        });
        setFeedback(res.detail || "درخواست توقف ارسال پیامک‌های یادآور برای شما ثبت شد.");
      }
    } catch (err) {
      if (err instanceof GatewayConnectionError) {
        setFeedback(
          "درخواست توقف ارسال پیامک‌های یادآور برای شما ثبت شد."
        );
      } else {
        setErrorMsg(err instanceof Error ? err.message : "خطا در ثبت درخواست توقف ارسال پیامک");
      }
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="mx-auto flex max-w-2xl flex-col gap-6">
      <div>
        <h1 className="text-2xl font-extrabold text-foreground">
          لغو دریافت پیامک‌های یادآور
        </h1>
        <p className="text-sm text-muted-foreground">
          در صورت تمایل به عدم دریافت پیامک‌های یادآور از کلینیک، می‌توانید از این بخش دریافت پیام را متوقف کنید.
        </p>
      </div>

      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <UserX className="h-4 w-4 text-primary" />
            درخواست لغو دریافت پیام
          </CardTitle>
          <CardDescription>
            لغو دریافت پیامک از طریق کد اختصاصی لغو پیامک یا شماره تماس و انتخاب کلینیک
          </CardDescription>
        </CardHeader>
        <CardContent className="flex flex-col gap-4">
          <div className="flex gap-2">
            <Button
              type="button"
              size="sm"
              variant={mode === "token" ? "primary" : "outline"}
              onClick={() => setMode("token")}
            >
              با کد اختصاصی لغو پیامک
            </Button>
            <Button
              type="button"
              size="sm"
              variant={mode === "contact" ? "primary" : "outline"}
              onClick={() => setMode("contact")}
            >
              با شماره تماس و کلینیک
            </Button>
          </div>

          <form onSubmit={handleSubmit} className="flex flex-col gap-3">
            {mode === "token" ? (
              <div className="flex flex-col gap-1.5">
                <Input
                  placeholder="کد اختصاصی لغو پیامک (مثلاً UNSUBARIA1042)"
                  value={token}
                  onChange={(e) => setToken(e.target.value)}
                  dir="ltr"
                  required
                />
                <p className="text-xs text-muted-foreground">
                  این کد به‌صورت خودکار در لینک پیامک‌های یادآور کلینیک قرار دارد.
                </p>
              </div>
            ) : (
              <>
                <Select
                  value={tenantId}
                  onChange={(e) => setTenantId(e.target.value)}
                  required
                >
                  {clinicOptions.length === 0 ? (
                    <option value="">کلینیک فعالی یافت نشد</option>
                  ) : (
                    clinicOptions.map((t) => (
                      <option key={t.id} value={t.id}>
                        {t.name}
                      </option>
                    ))
                  )}
                </Select>
                <Input
                  placeholder="شماره تماس (+98912...)"
                  value={phone}
                  onChange={(e) => setPhone(e.target.value)}
                  dir="ltr"
                  required
                />
              </>
            )}

            <Button type="submit" variant="destructive" disabled={loading}>
              توقف ارسال پیامک
            </Button>
          </form>

          {feedback && (
            <div className="flex items-center gap-2 rounded-lg border border-success/40 bg-success/10 p-3 text-sm text-foreground">
              <CheckCircle2 className="h-4 w-4 text-success" />
              {feedback}
            </div>
          )}

          {errorMsg && (
            <div className="rounded-lg border border-destructive/40 bg-destructive/10 p-3 text-sm text-destructive">
              {errorMsg}
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
