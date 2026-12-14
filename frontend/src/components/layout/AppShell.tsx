import type { ReactNode } from "react";
import {
  Activity,
  Bell,
  Building2,
  CalendarClock,
  LayoutDashboard,
  Moon,
  RefreshCw,
  ShieldCheck,
  Sun,
  TicketCheck,
  UserCheck,
  UserX,
} from "lucide-react";
import { useTheme } from "../../context/ThemeContext";
import { useTenant } from "../../context/TenantContext";
import { translateLabel } from "../../lib/format";
import { Badge, statusBadgeVariant } from "../ui/Badge";
import { Button } from "../ui/Button";
import { Select } from "../ui/Select";

export type WorkspaceMode = "admin" | "user";
export type AdminTab =
  | "overview"
  | "tenants"
  | "retention"
  | "notifications"
  | "logs";
export type UserTab = "followup" | "unsubscribe";

interface AppShellProps {
  workspaceMode: WorkspaceMode;
  onChangeWorkspaceMode: (mode: WorkspaceMode) => void;
  adminTab: AdminTab;
  onChangeAdminTab: (tab: AdminTab) => void;
  userTab: UserTab;
  onChangeUserTab: (tab: UserTab) => void;
  children: ReactNode;
}

const ADMIN_NAV: { id: AdminTab; label: string; icon: typeof LayoutDashboard }[] = [
  { id: "overview", label: "نمای کلی و ROI", icon: LayoutDashboard },
  { id: "tenants", label: "سازمان، کاربران و اشتراک", icon: Building2 },
  { id: "retention", label: "موتور بازگشت و زمان‌بندی", icon: CalendarClock },
  { id: "notifications", label: "اعلان‌ها و تحویل پیام", icon: Bell },
  { id: "logs", label: "لاگ فعالیت‌ها و Gateway", icon: Activity },
];

const USER_NAV: { id: UserTab; label: string; icon: typeof TicketCheck }[] = [
  { id: "followup", label: "تایید یادآور با کد پیگیری", icon: TicketCheck },
  { id: "unsubscribe", label: "مدیریت ترجیحات و لغو اشتراک", icon: UserX },
];

export function AppShell({
  workspaceMode,
  onChangeWorkspaceMode,
  adminTab,
  onChangeAdminTab,
  userTab,
  onChangeUserTab,
  children,
}: AppShellProps) {
  const { theme, toggleTheme } = useTheme();
  const {
    tenants,
    activeTenantId,
    activeSubscription,
    isDemoMode,
    connectionNotice,
    lastCorrelationId,
    setActiveTenantId,
    retryLiveConnection,
  } = useTenant();

  return (
    <div className="min-h-screen bg-background text-foreground" dir="rtl">
      <header className="sticky top-0 z-30 border-b border-border bg-card/95 backdrop-blur">
        <div className="mx-auto flex max-w-7xl flex-col gap-3 px-4 py-3 lg:flex-row lg:items-center lg:justify-between">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-3">
              <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-primary text-primary-foreground shadow-sm">
                <ShieldCheck className="h-5 w-5" />
              </div>
              <div>
                <div className="flex items-center gap-2">
                  <span className="text-lg font-extrabold tracking-tight text-foreground">
                    DrFlow
                  </span>
                  <Badge variant={isDemoMode ? "warning" : "success"}>
                    {isDemoMode ? "حالت دمو (آفلاین)" : "متصل به Gateway"}
                  </Badge>
                </div>
                <p className="text-xs text-muted-foreground">
                  پلتفرم هوشمند حفظ و بازگشت مراجعین کلینیک‌ها
                </p>
              </div>
            </div>

            <div className="flex items-center gap-1 rounded-lg border border-border bg-muted p-1">
              <button
                type="button"
                onClick={() => onChangeWorkspaceMode("admin")}
                className={`flex items-center gap-1.5 rounded-md px-3 py-1.5 text-xs font-semibold transition-all duration-200 ${
                  workspaceMode === "admin"
                    ? "bg-card text-foreground shadow-sm"
                    : "text-muted-foreground hover:text-foreground"
                }`}
              >
                <Building2 className="h-3.5 w-3.5" />
                پنل ادمین و سازمان
              </button>
              <button
                type="button"
                onClick={() => onChangeWorkspaceMode("user")}
                className={`flex items-center gap-1.5 rounded-md px-3 py-1.5 text-xs font-semibold transition-all duration-200 ${
                  workspaceMode === "user"
                    ? "bg-card text-foreground shadow-sm"
                    : "text-muted-foreground hover:text-foreground"
                }`}
              >
                <UserCheck className="h-3.5 w-3.5" />
                بخش کاربری و مراجعین
              </button>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {workspaceMode === "admin" && (
              <div className="flex items-center gap-2">
                <span className="text-xs font-medium text-muted-foreground">
                  سازمان فعال:
                </span>
                <div className="w-56">
                  <Select
                    aria-label="انتخاب سازمان فعال"
                    value={activeTenantId}
                    onChange={(e) => setActiveTenantId(e.target.value)}
                  >
                    {tenants.map((t) => (
                      <option key={t.id} value={t.id}>
                        {t.name}
                      </option>
                    ))}
                  </Select>
                </div>
                {activeSubscription && (
                  <Badge variant={statusBadgeVariant(activeSubscription.status)}>
                    {translateLabel(activeSubscription.status)}
                  </Badge>
                )}
              </div>
            )}

            {lastCorrelationId && (
              <span
                title={`آخرین شناسه ردیابی درخواست: ${lastCorrelationId}`}
                className="hidden rounded-md border border-border bg-muted px-2 py-1 font-mono text-[11px] text-muted-foreground sm:inline-block"
              >
                CID: {lastCorrelationId.slice(0, 8)}
              </span>
            )}

            {isDemoMode && (
              <Button
                variant="outline"
                size="sm"
                onClick={() => void retryLiveConnection()}
              >
                <RefreshCw className="h-3.5 w-3.5" />
                اتصال مجدد
              </Button>
            )}

            <Button
              variant="outline"
              size="sm"
              aria-label={theme === "dark" ? "تغییر به حالت روشن" : "تغییر به حالت تاریک"}
              onClick={toggleTheme}
            >
              {theme === "dark" ? (
                <Sun className="h-4 w-4" />
              ) : (
                <Moon className="h-4 w-4" />
              )}
            </Button>
          </div>
        </div>
      </header>

      {connectionNotice && (
        <div className="border-b border-warning/30 bg-warning/10 px-4 py-2 text-center text-xs font-medium text-foreground">
          {connectionNotice}
        </div>
      )}

      <div className="mx-auto grid max-w-7xl grid-cols-1 gap-6 px-4 py-6 lg:grid-cols-[240px_1fr]">
        <aside className="flex flex-col gap-2">
          <div className="rounded-xl border border-border bg-card p-3 shadow-sm">
            <p className="mb-2 px-2 text-xs font-semibold text-muted-foreground">
              {workspaceMode === "admin"
                ? "مدیریت سازمان (Multi-Tenant)"
                : "پورتال عمومی مراجعین"}
            </p>
            <nav className="flex flex-row gap-1 overflow-x-auto lg:flex-col">
              {workspaceMode === "admin"
                ? ADMIN_NAV.map((item) => {
                    const Icon = item.icon;
                    const active = adminTab === item.id;
                    return (
                      <button
                        key={item.id}
                        type="button"
                        onClick={() => onChangeAdminTab(item.id)}
                        className={`flex shrink-0 items-center gap-2.5 rounded-lg px-3 py-2 text-sm font-medium transition-all duration-200 active:scale-95 ${
                          active
                            ? "bg-primary text-primary-foreground shadow-sm"
                            : "text-foreground hover:bg-muted"
                        }`}
                      >
                        <Icon className="h-4 w-4" />
                        <span>{item.label}</span>
                      </button>
                    );
                  })
                : USER_NAV.map((item) => {
                    const Icon = item.icon;
                    const active = userTab === item.id;
                    return (
                      <button
                        key={item.id}
                        type="button"
                        onClick={() => onChangeUserTab(item.id)}
                        className={`flex shrink-0 items-center gap-2.5 rounded-lg px-3 py-2 text-sm font-medium transition-all duration-200 active:scale-95 ${
                          active
                            ? "bg-primary text-primary-foreground shadow-sm"
                            : "text-foreground hover:bg-muted"
                        }`}
                      >
                        <Icon className="h-4 w-4" />
                        <span>{item.label}</span>
                      </button>
                    );
                  })}
            </nav>
          </div>

          {workspaceMode === "admin" && activeTenantId && (
            <div className="rounded-xl border border-border bg-card p-4 text-xs shadow-sm">
              <p className="mb-1 font-semibold text-foreground">شناسه مستأجر فعال</p>
              <p className="break-all font-mono text-[11px] text-muted-foreground">
                {activeTenantId}
              </p>
            </div>
          )}
        </aside>

        <main className="min-w-0 animate-fade-up">{children}</main>
      </div>
    </div>
  );
}
