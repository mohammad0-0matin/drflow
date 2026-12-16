import { useCallback, useEffect, useState, type FormEvent } from "react";
import {
  CalendarClock,
  ExternalLink,
  Play,
  Plus,
  Sparkles,
  UserPlus,
} from "lucide-react";
import { useTenant } from "../../context/TenantContext";
import { gatewayApi } from "../../lib/api";
import { DEMO_PATIENTS, DEMO_RULES, DEMO_SCHEDULES } from "../../lib/demoData";
import {
  formatPersianDateTime,
  formatPersianNumber,
  translateLabel,
} from "../../lib/format";
import type { FollowUpSchedule, Patient, RetentionRule } from "../../lib/types";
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

interface RetentionPageProps {
  onOpenUserFollowUp: (tokenCode: string) => void;
}

export function RetentionPage({ onOpenUserFollowUp }: RetentionPageProps) {
  const { activeTenantId, isDemoMode } = useTenant();
  const [patients, setPatients] = useState<Patient[]>([]);
  const [rules, setRules] = useState<RetentionRule[]>([]);
  const [schedules, setSchedules] = useState<FollowUpSchedule[]>([]);
  const [feedback, setFeedback] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  // Patient form
  const [patName, setPatName] = useState("");
  const [patPhone, setPatPhone] = useState("");
  // Rule form
  const [ruleTitle, setRuleTitle] = useState("");
  const [ruleCategory, setRuleCategory] = useState("beauty");
  const [ruleDays, setRuleDays] = useState("30");
  const [rulePrefix, setRulePrefix] = useState("DRF");
  // Visit form
  const [visitPatientId, setVisitPatientId] = useState("");
  const [visitRuleId, setVisitRuleId] = useState("");

  const loadData = useCallback(async () => {
    if (!activeTenantId) return;
    setErrorMsg(null);
    if (isDemoMode) {
      const pList = DEMO_PATIENTS.filter((p) => p.tenant_id === activeTenantId);
      const rList = DEMO_RULES.filter((r) => r.tenant_id === activeTenantId);
      const sList = DEMO_SCHEDULES.filter((s) => s.tenant_id === activeTenantId);
      setPatients(pList);
      setRules(rList);
      setSchedules(sList);
      if (pList[0]) setVisitPatientId(pList[0].id);
      if (rList[0]) setVisitRuleId(rList[0].id);
      return;
    }

    try {
      const [pList, rList, sList] = await Promise.all([
        gatewayApi.listPatients(activeTenantId),
        gatewayApi.listRules(activeTenantId),
        gatewayApi.listSchedules(activeTenantId),
      ]);
      setPatients(pList);
      setRules(rList);
      setSchedules(sList);
      if (pList[0]) setVisitPatientId(pList[0].id);
      if (rList[0]) setVisitRuleId(rList[0].id);
    } catch (err) {
      setErrorMsg(
        err instanceof Error ? err.message : "خطا در دریافت اطلاعات موتور بازگشت"
      );
    }
  }, [activeTenantId, isDemoMode]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  async function handleCreatePatient(e: FormEvent) {
    e.preventDefault();
    setFeedback(null);
    setErrorMsg(null);
    try {
      if (isDemoMode) {
        const created: Patient = {
          id: `pat-${Date.now()}`,
          tenant_id: activeTenantId,
          full_name: patName.trim(),
          phone: patPhone.trim(),
          email: "",
          opted_out: false,
          external_ref: "",
          created_at: new Date().toISOString(),
        };
        setPatients((prev) => [created, ...prev]);
        setVisitPatientId(created.id);
      } else {
        const created = await gatewayApi.createPatient(activeTenantId, {
          full_name: patName.trim(),
          phone: patPhone.trim(),
        });
        setPatients((prev) => [created, ...prev]);
        setVisitPatientId(created.id);
      }
      setPatName("");
      setPatPhone("");
      setFeedback("پرونده بیمار جدید ثبت شد.");
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "خطا در ثبت بیمار");
    }
  }

  async function handleCreateRule(e: FormEvent) {
    e.preventDefault();
    setFeedback(null);
    setErrorMsg(null);
    try {
      const days = Math.max(1, Number(ruleDays) || 30);
      if (isDemoMode) {
        const created: RetentionRule = {
          id: `rule-${Date.now()}`,
          tenant_id: activeTenantId,
          title: ruleTitle.trim(),
          category: ruleCategory,
          trigger_after_days: days,
          discount_code_prefix: rulePrefix.trim().toUpperCase() || "DRF",
          channel: "sms",
          template_code: "visit_followup_30d",
          estimated_cost: "20000.00",
          is_active: true,
          created_at: new Date().toISOString(),
        };
        setRules((prev) => [created, ...prev]);
        setVisitRuleId(created.id);
      } else {
        const created = await gatewayApi.createRule(activeTenantId, {
          title: ruleTitle.trim(),
          category: ruleCategory,
          trigger_after_days: days,
          discount_code_prefix: rulePrefix.trim().toUpperCase() || "DRF",
          channel: "sms",
          estimated_cost: "20000.00",
        });
        setRules((prev) => [created, ...prev]);
        setVisitRuleId(created.id);
      }
      setRuleTitle("");
      setFeedback("قانون بازگشت جدید با موفقیت تعریف شد.");
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "خطا در ثبت قانون بازگشت");
    }
  }

  async function handleRegisterVisit(e: FormEvent) {
    e.preventDefault();
    if (!visitPatientId) return;
    setFeedback(null);
    setErrorMsg(null);
    try {
      if (isDemoMode) {
        const patient = patients.find((p) => p.id === visitPatientId);
        const rule = rules.find((r) => r.id === visitRuleId) || rules[0];
        if (!patient || !rule) {
          setErrorMsg("بیمار یا قانون فعال انتخاب نشده است.");
          return;
        }
        const tokenCode = `DRF${Math.random().toString(36).slice(2, 8).toUpperCase()}`;
        const created: FollowUpSchedule = {
          id: `sch-${Date.now()}`,
          tenant_id: activeTenantId,
          patient: patient.id,
          patient_name: patient.full_name,
          rule: rule.id,
          rule_title: rule.title,
          visit_date: new Date().toISOString(),
          scheduled_for: new Date(
            Date.now() + rule.trigger_after_days * 86400 * 1000
          ).toISOString(),
          status: "pending",
          token_code: tokenCode,
          discount_code: `${rule.discount_code_prefix}-${tokenCode.slice(0, 6)}`,
          last_error: "",
          created_at: new Date().toISOString(),
        };
        setSchedules((prev) => [created, ...prev]);
        setFeedback(`مراجعه ثبت و زمان‌بندی با کد پیگیری ${tokenCode} ایجاد شد.`);
      } else {
        const res = await gatewayApi.registerVisit(activeTenantId, {
          patient_id: visitPatientId,
          rule_id: visitRuleId || undefined,
        });
        setSchedules((prev) => [...res.schedules, ...prev]);
        setFeedback(`${formatPersianNumber(res.created_count)} زمان‌بندی جدید ایجاد شد.`);
      }
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "خطا در ثبت مراجعه");
    }
  }

  async function handleProcessDue() {
    setFeedback(null);
    setErrorMsg(null);
    try {
      if (isDemoMode) {
        let count = 0;
        setSchedules((prev) =>
          prev.map((s) => {
            if (s.status === "pending") {
              count += 1;
              return { ...s, status: "queued" };
            }
            return s;
          })
        );
        setFeedback(
          `در حالت دمو ${formatPersianNumber(count)} زمان‌بندی در صف ارسال قرار گرفت.`
        );
      } else {
        const res = await gatewayApi.processDueSchedules(activeTenantId);
        const droppedText = res.dropped_count
          ? ` و ${formatPersianNumber(res.dropped_count)} یادآور منقضی‌شده رها (dropped) شد`
          : "";
        setFeedback(
          `پردازش انجام شد: ${formatPersianNumber(res.queued_count)} زمان‌بندی در صف ارسال قرار گرفت${droppedText}.`
        );
        await loadData();
      }
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "خطا در پردازش سررسیدها");
    }
  }

  async function handleMarkDropped(scheduleId: string) {
    setFeedback(null);
    setErrorMsg(null);
    try {
      if (isDemoMode) {
        setSchedules((prev) =>
          prev.map((s) => (s.id === scheduleId ? { ...s, status: "dropped" } : s))
        );
        setFeedback("وضعیت یادآور به رهاشده (dropped) تغییر یافت و ارسال متوقف شد.");
      } else {
        const updated = await gatewayApi.markScheduleDropped(
          activeTenantId,
          scheduleId
        );
        setSchedules((prev) =>
          prev.map((s) => (s.id === scheduleId ? updated : s))
        );
        setFeedback("وضعیت یادآور به رهاشده (dropped) تغییر یافت.");
      }
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "خطا در تغییر وضعیت یادآور");
    }
  }

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-extrabold text-foreground">
            موتور بازگشت بیمار و زمان‌بندی‌ها
          </h1>
          <p className="text-sm text-muted-foreground">
            مدیریت پرونده بیماران، قوانین بازگشت (`RetentionRule`)، ثبت مراجعه و پردازش سررسیدها
          </p>
        </div>
        <Button onClick={() => void handleProcessDue()}>
          <Play className="h-4 w-4" />
          پردازش سررسیدها (Process Due)
        </Button>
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

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <UserPlus className="h-4 w-4 text-primary" />
              ثبت بیمار جدید
            </CardTitle>
          </CardHeader>
          <CardContent>
            <form onSubmit={handleCreatePatient} className="flex flex-col gap-3">
              <Input
                placeholder="نام بیمار"
                value={patName}
                onChange={(e) => setPatName(e.target.value)}
                required
              />
              <Input
                placeholder="شماره تماس (+98912...)"
                value={patPhone}
                onChange={(e) => setPatPhone(e.target.value)}
                dir="ltr"
                required
              />
              <Button type="submit" variant="outline">
                <Plus className="h-4 w-4" />
                ثبت پرونده بیمار
              </Button>
            </form>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <Sparkles className="h-4 w-4 text-primary" />
              تعریف قانون بازگشت
            </CardTitle>
          </CardHeader>
          <CardContent>
            <form onSubmit={handleCreateRule} className="flex flex-col gap-3">
              <Input
                placeholder="عنوان قانون (مثلاً چکاپ ۳۰ روزه)"
                value={ruleTitle}
                onChange={(e) => setRuleTitle(e.target.value)}
                required
              />
              <div className="grid grid-cols-3 gap-2">
                <Select
                  value={ruleCategory}
                  onChange={(e) => setRuleCategory(e.target.value)}
                >
                  <option value="beauty">زیبایی</option>
                  <option value="checkup">چکاپ</option>
                  <option value="post_visit">پس از مراجعه</option>
                </Select>
                <Input
                  type="number"
                  min={1}
                  placeholder="روز"
                  value={ruleDays}
                  onChange={(e) => setRuleDays(e.target.value)}
                  required
                />
                <Input
                  placeholder="پیشوند تخفیف"
                  value={rulePrefix}
                  onChange={(e) => setRulePrefix(e.target.value)}
                  dir="ltr"
                />
              </div>
              <Button type="submit" variant="outline">
                <Plus className="h-4 w-4" />
                ایجاد قانون بازگشت
              </Button>
            </form>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <CalendarClock className="h-4 w-4 text-primary" />
              ثبت مراجعه و تولید توکن پیگیری
            </CardTitle>
          </CardHeader>
          <CardContent>
            <form onSubmit={handleRegisterVisit} className="flex flex-col gap-3">
              <Select
                value={visitPatientId}
                onChange={(e) => setVisitPatientId(e.target.value)}
              >
                {patients.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.full_name} ({p.phone})
                  </option>
                ))}
              </Select>
              <Select
                value={visitRuleId}
                onChange={(e) => setVisitRuleId(e.target.value)}
              >
                {rules.map((r) => (
                  <option key={r.id} value={r.id}>
                    {r.title} (+{formatPersianNumber(r.trigger_after_days)} روز)
                  </option>
                ))}
              </Select>
              <Button type="submit">ثبت مراجعه و ساخت زمان‌بندی</Button>
            </form>
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>زمان‌بندی‌های پیگیری (`FollowUpSchedule`)</CardTitle>
          <CardDescription>
            هر زمان‌بندی دارای `token_code` یکتا برای تایید بازگشت توسط بیمار در بخش کاربری است
          </CardDescription>
        </CardHeader>
        <CardContent>
          <div className="overflow-x-auto">
            <table className="w-full text-right text-sm">
              <thead>
                <tr className="border-b border-border text-xs text-muted-foreground">
                  <th className="py-2.5 pl-4 font-semibold">بیمار</th>
                  <th className="py-2.5 pl-4 font-semibold">قانون بازگشت</th>
                  <th className="py-2.5 pl-4 font-semibold">کد پیگیری</th>
                  <th className="py-2.5 pl-4 font-semibold">کد تخفیف</th>
                  <th className="py-2.5 pl-4 font-semibold">موعد پیگیری</th>
                  <th className="py-2.5 pl-4 font-semibold">وضعیت</th>
                  <th className="py-2.5 font-semibold">لینک بیمار</th>
                </tr>
              </thead>
              <tbody>
                {schedules.length === 0 ? (
                  <tr>
                    <td colSpan={7} className="py-4 text-center text-xs text-muted-foreground">
                      زمان‌بندی پیگیری برای این سازمان ثبت نشده است.
                    </td>
                  </tr>
                ) : (
                  schedules.map((sch) => (
                    <tr key={sch.id} className="border-b border-border/60">
                      <td className="py-3 pl-4 font-medium text-foreground">
                        {sch.patient_name}
                      </td>
                      <td className="py-3 pl-4 text-xs text-muted-foreground">
                        {sch.rule_title}
                      </td>
                      <td className="py-3 pl-4 font-mono text-xs font-semibold text-primary">
                        {sch.token_code}
                      </td>
                      <td className="py-3 pl-4 font-mono text-xs text-muted-foreground">
                        {sch.discount_code || "—"}
                      </td>
                      <td className="py-3 pl-4 text-xs text-muted-foreground">
                        {formatPersianDateTime(sch.scheduled_for)}
                      </td>
                      <td className="py-3 pl-4">
                        <Badge variant={statusBadgeVariant(sch.status)}>
                          {translateLabel(sch.status)}
                        </Badge>
                      </td>
                      <td className="py-3">
                        <div className="flex flex-wrap gap-1.5">
                          <Button
                            size="sm"
                            variant="outline"
                            onClick={() => onOpenUserFollowUp(sch.token_code)}
                          >
                            <ExternalLink className="h-3.5 w-3.5" />
                            مشاهده
                          </Button>
                          {sch.status !== "converted" &&
                            sch.status !== "dropped" &&
                            sch.status !== "cancelled" && (
                              <Button
                                size="sm"
                                variant="destructive"
                                onClick={() => void handleMarkDropped(sch.id)}
                              >
                                رهاشده (`dropped`)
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
