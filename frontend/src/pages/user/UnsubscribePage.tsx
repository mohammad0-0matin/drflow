import { useState, type FormEvent } from "react";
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

export function UnsubscribePage() {
  const { tenants, isDemoMode } = useTenant();
  const [mode, setMode] = useState<"token" | "contact">("token");
  const [token, setToken] = useState("UNSUBARIA1042");
  const [tenantId, setTenantId] = useState(tenants[0]?.id || DEMO_TENANTS[0].id);
  const [phone, setPhone] = useState("");
  const [loading, setLoading] = useState(false);
  const [feedback, setFeedback] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setLoading(true);
    setFeedback(null);
    setErrorMsg(null);

    try {
      if (isDemoMode) {
        setFeedback(
          "لغو اشتراک پیام‌های یادآور در حالت دمو ثبت شد و ارسال‌های آتی مسدود می‌شوند."
        );
      } else if (mode === "token") {
        const res = await gatewayApi.publicUnsubscribeByToken(token);
        setFeedback(res.detail);
      } else {
        const res = await gatewayApi.publicUnsubscribeByContact({
          tenant_id: tenantId,
          recipient_phone: phone.trim(),
        });
        setFeedback(res.detail);
      }
    } catch (err) {
      if (err instanceof GatewayConnectionError) {
        setFeedback(
          "لغو اشتراک پیام‌های یادآور در حالت دمو ثبت شد و ارسال‌های آتی مسدود می‌شوند."
        );
      } else {
        setErrorMsg(err instanceof Error ? err.message : "خطا در ثبت لغو اشتراک");
      }
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="mx-auto flex max-w-2xl flex-col gap-6">
      <div>
        <h1 className="text-2xl font-extrabold text-foreground">
          مدیریت ترجیحات ارتباطی و لغو اشتراک
        </h1>
        <p className="text-sm text-muted-foreground">
          در صورت تمایل به عدم دریافت پیام‌های یادآور از کلینیک، می‌توانید اشتراک خود را لغو کنید تا هم‌زمان در موتور بازگشت و سرویس اعلان اعمال شود.
        </p>
      </div>

      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <UserX className="h-4 w-4 text-primary" />
            درخواست لغو دریافت پیام (`Opt-Out`)
          </CardTitle>
          <CardDescription>
            لغو اشتراک از طریق توکن اختصاصی پیام یا شماره تماس و انتخاب سازمان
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
              با توکن لغو اشتراک
            </Button>
            <Button
              type="button"
              size="sm"
              variant={mode === "contact" ? "primary" : "outline"}
              onClick={() => setMode("contact")}
            >
              با شماره تماس و سازمان
            </Button>
          </div>

          <form onSubmit={handleSubmit} className="flex flex-col gap-3">
            {mode === "token" ? (
              <Input
                placeholder="توکن لغو اشتراک (نمونه دمو: UNSUBARIA1042)"
                value={token}
                onChange={(e) => setToken(e.target.value)}
                dir="ltr"
                required
              />
            ) : (
              <>
                <Select
                  value={tenantId}
                  onChange={(e) => setTenantId(e.target.value)}
                >
                  {tenants.map((t) => (
                    <option key={t.id} value={t.id}>
                      {t.name}
                    </option>
                  ))}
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
              لغو اشتراک دریافت پیام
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
