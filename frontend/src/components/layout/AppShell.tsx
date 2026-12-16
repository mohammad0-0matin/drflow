import type { ReactNode } from "react";
import {
  Building2,
  CalendarPlus,
  ClipboardList,
  Home,
  LogIn,
  LogOut,
  Moon,
  RefreshCw,
  ShieldCheck,
  Shield,
  Sun,
  TicketCheck,
  UserX,
} from "lucide-react";
import { useAuth } from "../../context/AuthContext";
import { useTenant } from "../../context/TenantContext";
import { useTheme } from "../../context/ThemeContext";
import { translateLabel } from "../../lib/format";
import { navigate } from "../../lib/router";
import { Badge, statusBadgeVariant } from "../ui/Badge";
import { Button } from "../ui/Button";

interface AppShellProps {
  currentPath: string;
  children: ReactNode;
}

export function AppShell({ currentPath, children }: AppShellProps) {
  const { theme, toggleTheme } = useTheme();
  const { user, isAuthenticated, logout } = useAuth();
  const {
    activeTenant,
    activeSubscription,
    isDemoMode,
    connectionNotice,
    retryLiveConnection,
  } = useTenant();

  const isPlatformAdmin = Boolean(user?.is_platform_admin);
  const hasClinic = Boolean(user?.tenant_id);

  function handleLogout() {
    logout();
    navigate("/");
  }

  const userSubtitle = isPlatformAdmin
    ? "ادمین کل پلتفرم"
    : hasClinic
      ? activeTenant?.name || user?.tenant_name || "مدیر کلینیک"
      : "حساب کاربری";

  return (
    <div className="min-h-screen bg-background text-foreground" dir="rtl">
      <header className="sticky top-0 z-30 border-b border-border bg-card/95 backdrop-blur">
        <div className="mx-auto flex max-w-7xl flex-col gap-3 px-4 py-3 lg:flex-row lg:items-center lg:justify-between">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <button
              type="button"
              onClick={() => navigate("/")}
              className="flex items-center gap-3 text-right transition-opacity hover:opacity-90"
            >
              <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-primary text-primary-foreground shadow-sm">
                <ShieldCheck className="h-5 w-5" />
              </div>
              <div>
                <div className="flex items-center gap-2">
                  <span className="text-lg font-extrabold tracking-tight text-foreground">
                    DrFlow
                  </span>
                  {isDemoMode && (
                    <Badge variant="warning">حالت دمو (آفلاین)</Badge>
                  )}
                </div>
                <p className="text-xs text-muted-foreground">
                  سامانه هوشمند نوبت‌دهی و پیگیری مراجعین
                </p>
              </div>
            </button>
          </div>

          <nav className="flex flex-wrap items-center gap-1.5">
            <Button
              size="sm"
              variant={currentPath === "/" ? "secondary" : "ghost"}
              onClick={() => navigate("/")}
            >
              <Home className="h-3.5 w-3.5" />
              خانه
            </Button>

            {isPlatformAdmin && (
              <Button
                size="sm"
                variant={currentPath.startsWith("/admin") ? "primary" : "ghost"}
                onClick={() => navigate("/admin")}
              >
                <Shield className="h-3.5 w-3.5" />
                پنل ادمین کل
              </Button>
            )}

            {isAuthenticated && (
              <Button
                size="sm"
                variant={currentPath.startsWith("/panel") ? "primary" : "ghost"}
                onClick={() => navigate("/panel")}
              >
                <Building2 className="h-3.5 w-3.5" />
                {hasClinic || isPlatformAdmin ? "پنل کلینیک" : "ثبت کلینیک"}
              </Button>
            )}

            <Button
              size="sm"
              variant={currentPath.startsWith("/book") ? "primary" : "ghost"}
              onClick={() => navigate("/book")}
            >
              <CalendarPlus className="h-3.5 w-3.5" />
              رزرو نوبت
            </Button>

            {isAuthenticated && (
              <Button
                size="sm"
                variant={
                  currentPath.startsWith("/my-bookings") ? "primary" : "ghost"
                }
                onClick={() => navigate("/my-bookings")}
              >
                <ClipboardList className="h-3.5 w-3.5" />
                رزروهای من
              </Button>
            )}

            <Button
              size="sm"
              variant={currentPath.startsWith("/followup") ? "secondary" : "ghost"}
              onClick={() => navigate("/followup")}
            >
              <TicketCheck className="h-3.5 w-3.5" />
              تایید یادآور
            </Button>

            <Button
              size="sm"
              variant={
                currentPath.startsWith("/unsubscribe") ? "secondary" : "ghost"
              }
              onClick={() => navigate("/unsubscribe")}
            >
              <UserX className="h-3.5 w-3.5" />
              لغو اشتراک
            </Button>
          </nav>

          <div className="flex flex-wrap items-center justify-end gap-2 shrink-0">
            {hasClinic && !isPlatformAdmin && activeTenant && (
              <div className="flex items-center gap-1.5 rounded-lg border border-border bg-muted/60 px-2.5 py-1.5 text-xs">
                <span className="font-semibold text-foreground">
                  {activeTenant.name}
                </span>
                {activeSubscription && (
                  <Badge variant={statusBadgeVariant(activeSubscription.status)}>
                    {translateLabel(activeSubscription.status)}
                  </Badge>
                )}
              </div>
            )}

            {isDemoMode && (
              <Button
                variant="outline"
                size="sm"
                onClick={() => void retryLiveConnection()}
              >
                <RefreshCw className="h-3.5 w-3.5" />
                تلاش مجدد
              </Button>
            )}

            <div className="flex items-center gap-2 rounded-xl border border-border bg-muted/40 px-2 py-1">
              {isAuthenticated && user && (
                <div className="hidden items-center gap-1.5 border-l border-border pl-2 text-right sm:flex">
                  <span className="text-xs font-bold text-foreground whitespace-nowrap">
                    {user.full_name || user.phone}
                  </span>
                  <span className="text-[11px] text-muted-foreground whitespace-nowrap">
                    / {userSubtitle}
                  </span>
                </div>
              )}

              <Button
                variant="ghost"
                size="sm"
                onClick={toggleTheme}
                aria-label="تغییر تم روشن یا تاریک"
                className="h-8 px-2.5"
              >
                {theme === "dark" ? (
                  <>
                    <Sun className="h-4 w-4" />
                    <span className="hidden sm:inline">روشن</span>
                  </>
                ) : (
                  <>
                    <Moon className="h-4 w-4" />
                    <span className="hidden sm:inline">تاریک</span>
                  </>
                )}
              </Button>

              {isAuthenticated && user ? (
                <Button
                  variant="outline"
                  size="sm"
                  onClick={handleLogout}
                  className="h-8"
                >
                  <LogOut className="h-3.5 w-3.5" />
                  خروج
                </Button>
              ) : (
                <Button
                  variant="primary"
                  size="sm"
                  onClick={() => navigate("/login")}
                  className="h-8"
                >
                  <LogIn className="h-3.5 w-3.5" />
                  ورود / ثبت‌نام
                </Button>
              )}
            </div>
          </div>
        </div>
      </header>

      {connectionNotice && (
        <div className="border-b border-warning/30 bg-warning/10 px-4 py-2 text-center text-xs font-medium text-warning">
          {connectionNotice}
        </div>
      )}

      <main className="mx-auto max-w-7xl px-4 py-6">{children}</main>
    </div>
  );
}
