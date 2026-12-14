import { useCallback, useEffect, useState, type FormEvent } from "react";
import { Building2, CreditCard, PauseCircle, PlayCircle, Plus, Users } from "lucide-react";
import { useTenant } from "../../context/TenantContext";
import { gatewayApi } from "../../lib/api";
import { DEMO_USERS } from "../../lib/demoData";
import {
  formatCurrencyToman,
  formatPersianDateTime,
  formatPersianNumber,
  translateLabel,
} from "../../lib/format";
import type { TenantUser } from "../../lib/types";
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
import { Select } from "../../components/ui/Select";

export function TenantsAndPlansPage() {
  const {
    tenants,
    activeTenantId,
    setActiveTenantId,
    plans,
    subscriptions,
    isDemoMode,
    createTenant,
    createSubscription,
    activateSubscription,
    suspendSubscription,
  } = useTenant();

  const [users, setUsers] = useState<TenantUser[]>([]);
  const [feedback, setFeedback] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  // Forms
  const [tenantName, setTenantName] = useState("");
  const [tenantSlug, setTenantSlug] = useState("");
  const [userName, setUserName] = useState("");
  const [userPhone, setUserPhone] = useState("");
  const [userRole, setUserRole] = useState<"admin" | "manager" | "staff" | "viewer">("staff");
  const [selectedPlanId, setSelectedPlanId] = useState("");

  useEffect(() => {
    if (!selectedPlanId && plans.length > 0) {
      setSelectedPlanId(plans[0].id);
    }
  }, [plans, selectedPlanId]);

  const loadUsers = useCallback(async () => {
    if (!activeTenantId) return;
    if (isDemoMode) {
      setUsers(DEMO_USERS.filter((u) => u.tenant_id === activeTenantId));
      return;
    }
    try {
      const list = await gatewayApi.listUsers(activeTenantId);
      setUsers(list);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "خطا در دریافت لیست کاربران");
    }
  }, [activeTenantId, isDemoMode]);

  useEffect(() => {
    void loadUsers();
  }, [loadUsers]);

  async function handleCreateTenant(e: FormEvent) {
    e.preventDefault();
    setFeedback(null);
    setErrorMsg(null);
    try {
      const created = await createTenant(tenantName.trim(), tenantSlug.trim());
      setTenantName("");
      setTenantSlug("");
      setFeedback(`سازمان «${created.name}» ایجاد و به‌عنوان مستأجر فعال انتخاب شد.`);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "خطا در ایجاد سازمان");
    }
  }

  async function handleCreateUser(e: FormEvent) {
    e.preventDefault();
    setFeedback(null);
    setErrorMsg(null);
    try {
      if (isDemoMode) {
        const created: TenantUser = {
          id: `u-${Date.now()}`,
          tenant_id: activeTenantId,
          full_name: userName.trim(),
          phone: userPhone.trim(),
          email: "",
          role: userRole,
          is_active: true,
          created_at: new Date().toISOString(),
        };
        setUsers((prev) => [created, ...prev]);
      } else {
        const created = await gatewayApi.createUser(activeTenantId, {
          full_name: userName.trim(),
          phone: userPhone.trim(),
          role: userRole,
        });
        setUsers((prev) => [created, ...prev]);
      }
      setUserName("");
      setUserPhone("");
      setFeedback("کاربر جدید در محدوده سازمان فعال اضافه شد.");
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "خطا در ثبت کاربر سازمان");
    }
  }

  async function handleCreateSubscription(e: FormEvent) {
    e.preventDefault();
    if (!selectedPlanId) return;
    setFeedback(null);
    setErrorMsg(null);
    try {
      await createSubscription(selectedPlanId, "active");
      setFeedback("اشتراک جدید برای سازمان فعال ثبت و رویداد همگام‌سازی منتشر شد.");
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "خطا در ثبت اشتراک");
    }
  }

  return (
    <div className="flex flex-col gap-6">
      <div>
        <h1 className="text-2xl font-extrabold text-foreground">
          مدیریت سازمان‌ها، کاربران و اشتراک
        </h1>
        <p className="text-sm text-muted-foreground">
          مدیریت چرخه حیات مستأجرها (`Tenant`)، کاربران مجاز و فعال‌سازی/تعلیق اشتراک‌ها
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

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <Building2 className="h-4 w-4 text-primary" />
              ثبت سازمان / کلینیک جدید
            </CardTitle>
            <CardDescription>
              ایجاد یک مستأجر مستقل و انتشار رویداد `tenant.created`
            </CardDescription>
          </CardHeader>
          <CardContent>
            <form onSubmit={handleCreateTenant} className="flex flex-col gap-3">
              <Input
                placeholder="نام سازمان (مثلاً کلینیک تخصصی مهر)"
                value={tenantName}
                onChange={(e) => setTenantName(e.target.value)}
                required
              />
              <Input
                placeholder="شناسه یکتا / Slug (مثلاً mehr-clinic)"
                value={tenantSlug}
                onChange={(e) => setTenantSlug(e.target.value)}
                dir="ltr"
                required
              />
              <Button type="submit">
                <Plus className="h-4 w-4" />
                ایجاد سازمان جدید
              </Button>
            </form>

            <div className="mt-5 flex flex-col gap-2">
              <p className="text-xs font-semibold text-muted-foreground">
                سازمان‌های ثبت‌شده
              </p>
              {tenants.map((t) => (
                <div
                  key={t.id}
                  className={`flex items-center justify-between rounded-lg border px-3 py-2.5 text-sm transition-colors ${
                    t.id === activeTenantId
                      ? "border-primary bg-accent/50"
                      : "border-border bg-background"
                  }`}
                >
                  <div>
                    <p className="font-semibold text-foreground">{t.name}</p>
                    <p className="font-mono text-xs text-muted-foreground">{t.slug}</p>
                  </div>
                  <Button
                    variant={t.id === activeTenantId ? "secondary" : "outline"}
                    size="sm"
                    onClick={() => setActiveTenantId(t.id)}
                  >
                    {t.id === activeTenantId ? "فعال" : "انتخاب"}
                  </Button>
                </div>
              ))}
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <Users className="h-4 w-4 text-primary" />
              کاربران سازمان فعال
            </CardTitle>
            <CardDescription>
              ایزوله‌شده با هدر `X-Tenant-ID` و کنترل سقف کاربران پلن
            </CardDescription>
          </CardHeader>
          <CardContent>
            <form onSubmit={handleCreateUser} className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <Input
                placeholder="نام و نام خانوادگی"
                value={userName}
                onChange={(e) => setUserName(e.target.value)}
                required
              />
              <Input
                placeholder="شماره تماس (0912...)"
                value={userPhone}
                onChange={(e) => setUserPhone(e.target.value)}
                dir="ltr"
                required
              />
              <Select
                value={userRole}
                onChange={(e) =>
                  setUserRole(e.target.value as "admin" | "manager" | "staff" | "viewer")
                }
              >
                <option value="admin">ادمین سازمان</option>
                <option value="manager">مدیر</option>
                <option value="staff">اپراتور / کارشناس</option>
                <option value="viewer">مشاهده‌گر</option>
              </Select>
              <Button type="submit">
                <Plus className="h-4 w-4" />
                افزودن کاربر
              </Button>
            </form>

            <div className="mt-5 flex flex-col gap-2">
              {users.length === 0 ? (
                <p className="text-xs text-muted-foreground">
                  کاربری برای این سازمان ثبت نشده است.
                </p>
              ) : (
                users.map((u) => (
                  <div
                    key={u.id}
                    className="flex items-center justify-between rounded-lg border border-border px-3 py-2 text-sm"
                  >
                    <div>
                      <p className="font-medium text-foreground">{u.full_name}</p>
                      <p className="text-xs text-muted-foreground" dir="ltr">
                        {u.phone || u.email}
                      </p>
                    </div>
                    <Badge variant="default">{translateLabel(u.role)}</Badge>
                  </div>
                ))
              )}
            </div>
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <CreditCard className="h-4 w-4 text-primary" />
            پلن‌ها و وضعیت اشتراک سازمان
          </CardTitle>
          <CardDescription>
            انتخاب پلن، فعال‌سازی (`subscription.activated`) و تعلیق آنی اشتراک (`subscription.suspended`)
          </CardDescription>
        </CardHeader>
        <CardContent className="flex flex-col gap-5">
          <form
            onSubmit={handleCreateSubscription}
            className="flex flex-col gap-3 rounded-lg border border-border bg-muted/30 p-4 sm:flex-row sm:items-center"
          >
            <div className="flex-1">
              <Select
                value={selectedPlanId}
                onChange={(e) => setSelectedPlanId(e.target.value)}
              >
                {plans.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.name} — {formatCurrencyToman(p.monthly_price)} (سهمیه{" "}
                    {formatPersianNumber(p.message_quota)} پیام)
                  </option>
                ))}
              </Select>
            </div>
            <Button type="submit">ثبت و فعال‌سازی اشتراک جدید</Button>
          </form>

          <div className="overflow-x-auto">
            <table className="w-full text-right text-sm">
              <thead>
                <tr className="border-b border-border text-xs text-muted-foreground">
                  <th className="py-2.5 pl-4 font-semibold">پلن</th>
                  <th className="py-2.5 pl-4 font-semibold">وضعیت</th>
                  <th className="py-2.5 pl-4 font-semibold">مصرف سهمیه</th>
                  <th className="py-2.5 pl-4 font-semibold">اعتبار تا</th>
                  <th className="py-2.5 font-semibold">عملیات</th>
                </tr>
              </thead>
              <tbody>
                {subscriptions.length === 0 ? (
                  <tr>
                    <td colSpan={5} className="py-4 text-center text-xs text-muted-foreground">
                      اشتراکی برای این سازمان یافت نشد.
                    </td>
                  </tr>
                ) : (
                  subscriptions.map((sub) => (
                    <tr key={sub.id} className="border-b border-border/60">
                      <td className="py-3 pl-4 font-medium text-foreground">
                        {sub.plan_detail?.name || sub.plan}
                      </td>
                      <td className="py-3 pl-4">
                        <Badge variant={statusBadgeVariant(sub.status)}>
                          {translateLabel(sub.status)}
                        </Badge>
                      </td>
                      <td className="py-3 pl-4 text-xs text-muted-foreground">
                        {formatPersianNumber(sub.used_quota)} /{" "}
                        {formatPersianNumber(sub.plan_detail?.message_quota ?? 0)}
                      </td>
                      <td className="py-3 pl-4 text-xs text-muted-foreground">
                        {formatPersianDateTime(sub.ends_at)}
                      </td>
                      <td className="py-3">
                        <div className="flex flex-wrap gap-2">
                          {sub.status !== "active" && (
                            <Button
                              size="sm"
                              variant="outline"
                              onClick={() => void activateSubscription(sub.id)}
                            >
                              <PlayCircle className="h-3.5 w-3.5" />
                              فعال‌سازی
                            </Button>
                          )}
                          {sub.status !== "suspended" && (
                            <Button
                              size="sm"
                              variant="destructive"
                              onClick={() => void suspendSubscription(sub.id)}
                            >
                              <PauseCircle className="h-3.5 w-3.5" />
                              تعلیق اشتراک
                            </Button>
                          )}
                        </div>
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
