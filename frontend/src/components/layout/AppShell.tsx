import { useEffect, useState, type ReactNode } from "react";
import {
  Building2,
  CalendarPlus,
  ClipboardList,
  HelpCircle,
  Home,
  LogIn,
  LogOut,
  Moon,
  RefreshCw,
  ShieldCheck,
  Shield,
  Sun,
  TicketCheck,
  User,
  UserX,
} from "lucide-react";
import { useAuth } from "../../context/AuthContext";
import { useTenant } from "../../context/TenantContext";
import { useTheme } from "../../context/ThemeContext";
import { translateLabel } from "../../lib/format";
import {
  hasSeenProductTour,
  markProductTourSeen,
  startProductTour,
} from "../../lib/productTour";
import { navigate } from "../../lib/router";
import { Badge, statusBadgeVariant } from "../ui/Badge";
import { Button } from "../ui/Button";
import { ProfileModal } from "./ProfileModal";

interface AppShellProps {
  currentPath: string;
  children: ReactNode;
}

export function AppShell({ currentPath, children }: AppShellProps) {
  const { theme, toggleTheme } = useTheme();
  const { user, isAuthenticated, logout } = useAuth();
  const [profileOpen, setProfileOpen] = useState(false);

  useEffect(() => {
    if (!user?.id) return;
    if (hasSeenProductTour(user.id)) return;
    let tourInstance: ReturnType<typeof startProductTour> = null;
    const timer = window.setTimeout(() => {
      tourInstance = startProductTour({
        onComplete: () => markProductTourSeen(user.id),
      });
    }, 150);
    return () => {
      window.clearTimeout(timer);
      tourInstance?.destroy();
    };
  }, [user?.id]);

  function handleStartTour() {
    startProductTour({
      onComplete: () => markProductTourSeen(user?.id),
    });
  }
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
    <div className="min-h-screen w-full max-w-full overflow-x-hidden bg-background text-foreground" dir="rtl">
      <header className="sticky top-0 z-30 w-full max-w-full border-b border-border bg-card/95 backdrop-blur">
        <div className="mx-auto flex w-full max-w-[1440px] min-w-0 flex-col px-4 sm:px-6">
          {/* Row 1: Brand Identity & User Profile / Actions */}
          <div className="flex flex-col gap-3 py-3 md:flex-row md:items-center md:justify-between">
            <div className="flex items-center justify-between gap-3 shrink-0">
              <button
                type="button"
                onClick={() => navigate("/")}
                className="flex items-center gap-3 text-right transition-opacity hover:opacity-90"
              >
                <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-primary text-primary-foreground shadow-sm">
                  <ShieldCheck className="h-6 w-6" />
                </div>
                <div>
                  <div className="flex items-center gap-2">
                    <span className="text-xl font-extrabold tracking-tight text-foreground">
                      DrFlow
                    </span>
                    {isDemoMode && (
                      <Badge variant="warning">حالت دمو (آفلاین)</Badge>
                    )}
                  </div>
                  <p className="whitespace-nowrap text-xs text-muted-foreground">
                    سامانه هوشمند نوبت‌دهی و پیگیری مراجعین
                  </p>
                </div>
              </button>
            </div>

            <div className="flex flex-wrap items-center justify-end gap-2.5 shrink-0">
              {hasClinic && !isPlatformAdmin && activeTenant && (
                <div className="flex items-center gap-2 rounded-xl border border-border bg-muted/60 px-3 py-1.5 text-sm">
                  <span className="whitespace-nowrap font-semibold text-foreground">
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
                  <RefreshCw className="h-4 w-4" />
                  تلاش مجدد
                </Button>
              )}

              <div className="flex flex-wrap items-center gap-2 rounded-xl border border-border bg-muted/40 px-2.5 py-1">
                {isAuthenticated && user && (
                  <button
                    type="button"
                    onClick={() => setProfileOpen(true)}
                    className="flex items-center gap-2 rounded-lg border-l border-border px-2 py-1 text-right transition-colors hover:bg-muted"
                    title="پروفایل من و تنظیم رمز عبور"
                    data-tour="header-profile"
                  >
                    <User className="h-4 w-4 text-primary shrink-0" />
                    <span className="hidden whitespace-nowrap text-sm font-bold text-foreground sm:inline">
                      {user.full_name || user.phone}
                    </span>
                    <span className="hidden whitespace-nowrap text-xs text-muted-foreground md:inline">
                      / {userSubtitle}
                    </span>
                    <span className="rounded-md bg-primary/10 px-2 py-0.5 text-xs font-semibold text-primary whitespace-nowrap">
                      پروفایل من
                    </span>
                  </button>
                )}

                <Button
                  variant="ghost"
                  size="sm"
                  onClick={handleStartTour}
                  aria-label="تور راهنما"
                  title="شروع تور تعاملی راهنمای سامانه"
                  className="px-2.5 whitespace-nowrap"
                  data-tour="header-tour-btn"
                >
                  <HelpCircle className="h-4 w-4" />
                  <span className="hidden sm:inline">تور راهنما</span>
                </Button>

                <Button
                  variant="ghost"
                  size="sm"
                  onClick={toggleTheme}
                  aria-label="تغییر تم روشن یا تاریک"
                  className="px-2.5 whitespace-nowrap"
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
                    className="whitespace-nowrap"
                  >
                    <LogOut className="h-4 w-4" />
                    خروج
                  </Button>
                ) : (
                  <Button
                    variant="primary"
                    size="sm"
                    onClick={() => navigate("/login")}
                    className="whitespace-nowrap"
                  >
                    <LogIn className="h-4 w-4" />
                    ورود / ثبت‌نام
                  </Button>
                )}
              </div>
            </div>
          </div>

          {/* Row 2: Centered Symmetrical Navigation Bar */}
          <nav className="flex min-w-0 max-w-full flex-wrap items-center justify-center gap-2 border-t border-border/60 py-2.5">
            <Button
              size="sm"
              variant={currentPath === "/" ? "secondary" : "ghost"}
              onClick={() => navigate("/")}
              className="h-9 px-3.5 whitespace-nowrap"
            >
              <Home className="h-4 w-4" />
              خانه
            </Button>

            {isPlatformAdmin && (
              <Button
                size="sm"
                variant={currentPath.startsWith("/admin") ? "primary" : "ghost"}
                onClick={() => navigate("/admin")}
                className="h-9 px-3.5 whitespace-nowrap"
              >
                <Shield className="h-4 w-4" />
                پنل ادمین کل
              </Button>
            )}

            {isAuthenticated && (
              <Button
                size="sm"
                variant={currentPath.startsWith("/panel") ? "primary" : "ghost"}
                onClick={() => navigate("/panel")}
                className="h-9 px-3.5 whitespace-nowrap"
                data-tour="nav-panel"
              >
                <Building2 className="h-4 w-4" />
                {hasClinic || isPlatformAdmin ? "پنل کلینیک" : "ثبت کلینیک"}
              </Button>
            )}

            <Button
              size="sm"
              variant={currentPath.startsWith("/book") ? "primary" : "ghost"}
              onClick={() => navigate("/book")}
              className="h-9 px-3.5 whitespace-nowrap"
              data-tour="nav-book"
            >
              <CalendarPlus className="h-4 w-4" />
              رزرو نوبت
            </Button>

            {isAuthenticated && (
              <Button
                size="sm"
                variant={
                  currentPath.startsWith("/my-bookings") ? "primary" : "ghost"
                }
                onClick={() => navigate("/my-bookings")}
                className="h-9 px-3.5 whitespace-nowrap"
                data-tour="nav-my-bookings"
              >
                <ClipboardList className="h-4 w-4" />
                رزروهای من
              </Button>
            )}

            <Button
              size="sm"
              variant={currentPath.startsWith("/followup") ? "secondary" : "ghost"}
              onClick={() => navigate("/followup")}
              className="h-9 px-3.5 whitespace-nowrap"
            >
              <TicketCheck className="h-4 w-4" />
              تایید یادآور
            </Button>

            <Button
              size="sm"
              variant={
                currentPath.startsWith("/unsubscribe") ? "secondary" : "ghost"
              }
              onClick={() => navigate("/unsubscribe")}
              className="h-9 px-3.5 whitespace-nowrap"
              data-tour="nav-unsubscribe"
            >
              <UserX className="h-4 w-4" />
              لغو دریافت پیامک
            </Button>
          </nav>
        </div>
      </header>

      {connectionNotice && (
        <div className="border-b border-warning/30 bg-warning/10 px-4 py-2 text-center text-sm font-medium text-warning">
          {connectionNotice}
        </div>
      )}

      <main className="mx-auto w-full min-w-0 max-w-[1440px] px-4 py-8 sm:px-6">{children}</main>

      <ProfileModal open={profileOpen} onClose={() => setProfileOpen(false)} />
    </div>
  );
}
