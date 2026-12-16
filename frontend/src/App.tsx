import { Lock, ShieldAlert } from "lucide-react";
import { AppShell } from "./components/layout/AppShell";
import { Button } from "./components/ui/Button";
import { Card, CardContent, CardHeader, CardTitle } from "./components/ui/Card";
import { DashboardSkeleton } from "./components/ui/Skeleton";
import { AuthProvider, useAuth } from "./context/AuthContext";
import { TenantProvider } from "./context/TenantContext";
import { ThemeProvider } from "./context/ThemeContext";
import { navigate, useLocation } from "./lib/router";
import type { UserRole } from "./lib/types";
import { AuthPage } from "./pages/auth/AuthPage";
import { BookAppointmentPage } from "./pages/customer/BookAppointmentPage";
import { MyBookingsPage } from "./pages/customer/MyBookingsPage";
import { HomePage } from "./pages/HomePage";
import { PlatformAdminPage } from "./pages/platformAdmin/PlatformAdminPage";
import { TenantPanelPage } from "./pages/tenantPanel/TenantPanelPage";
import { FollowUpPortalPage } from "./pages/user/FollowUpPortalPage";
import { UnsubscribePage } from "./pages/user/UnsubscribePage";

function RoleGuard({
  allowedRoles,
  currentPath,
  children,
}: {
  allowedRoles: UserRole[];
  currentPath: string;
  children: JSX.Element;
}) {
  const { user, loading, isAuthenticated } = useAuth();

  if (loading) {
    return <DashboardSkeleton />;
  }

  if (!isAuthenticated || !user) {
    return (
      <div className="mx-auto max-w-md py-8">
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-base">
              <Lock className="h-5 w-5 text-primary" />
              ورود به حساب کاربری الزامی است
            </CardTitle>
          </CardHeader>
          <CardContent className="flex flex-col gap-4 text-sm text-muted-foreground">
            <p>برای دسترسی به این بخش، ابتدا با شماره موبایل خود وارد سامانه شوید.</p>
            <div className="flex gap-2">
              <Button
                size="sm"
                onClick={() =>
                  navigate(`/login?next=${encodeURIComponent(currentPath)}`)
                }
              >
                ورود / ثبت‌نام
              </Button>
              <Button size="sm" variant="outline" onClick={() => navigate("/")}>
                بازگشت به خانه
              </Button>
            </div>
          </CardContent>
        </Card>
      </div>
    );
  }

  if (!allowedRoles.includes(user.role)) {
    const fallbackPath =
      user.role === "platform_admin"
        ? "/admin"
        : user.role === "tenant_owner"
          ? "/panel"
          : "/my-bookings";

    return (
      <div className="mx-auto max-w-md py-8">
        <Card className="border-destructive/40">
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-base text-destructive">
              <ShieldAlert className="h-5 w-5" />
              عدم دسترسی مجاز (۴۰۳)
            </CardTitle>
          </CardHeader>
          <CardContent className="flex flex-col gap-4 text-sm text-muted-foreground">
            <p>
              حساب کاربری شما اجازه مشاهده این پنل را ندارد. می‌توانید به پنل مجاز
              خود هدایت شوید.
            </p>
            <div className="flex gap-2">
              <Button size="sm" onClick={() => navigate(fallbackPath)}>
                انتقال به پنل من
              </Button>
              <Button size="sm" variant="outline" onClick={() => navigate("/")}>
                صفحه اصلی
              </Button>
            </div>
          </CardContent>
        </Card>
      </div>
    );
  }

  return children;
}

function DrFlowAppContent() {
  const { pathname } = useLocation();

  function renderPage() {
    if (pathname === "/" || pathname === "") {
      return <HomePage />;
    }
    if (pathname.startsWith("/login")) {
      return <AuthPage mode="login" />;
    }
    if (pathname.startsWith("/register")) {
      return <AuthPage mode="register" />;
    }
    if (pathname.startsWith("/admin")) {
      return (
        <RoleGuard allowedRoles={["platform_admin"]} currentPath={pathname}>
          <PlatformAdminPage currentPath={pathname} />
        </RoleGuard>
      );
    }
    if (pathname.startsWith("/panel")) {
      return (
        <RoleGuard
          allowedRoles={["tenant_owner", "platform_admin"]}
          currentPath={pathname}
        >
          <TenantPanelPage currentPath={pathname} />
        </RoleGuard>
      );
    }
    if (pathname.startsWith("/book")) {
      return (
        <RoleGuard
          allowedRoles={["customer", "tenant_owner", "platform_admin"]}
          currentPath={pathname}
        >
          <BookAppointmentPage />
        </RoleGuard>
      );
    }
    if (pathname.startsWith("/my-bookings")) {
      return (
        <RoleGuard
          allowedRoles={["customer", "tenant_owner", "platform_admin"]}
          currentPath={pathname}
        >
          <MyBookingsPage />
        </RoleGuard>
      );
    }
    if (pathname.startsWith("/followup/")) {
      const token = decodeURIComponent(
        pathname.replace("/followup/", "").replace(/\/+$/, "")
      );
      return <FollowUpPortalPage initialToken={token} />;
    }
    if (pathname.startsWith("/followup")) {
      return <FollowUpPortalPage />;
    }
    if (pathname.startsWith("/unsubscribe")) {
      return <UnsubscribePage />;
    }
    return <HomePage />;
  }

  return <AppShell currentPath={pathname}>{renderPage()}</AppShell>;
}

export default function App() {
  return (
    <ThemeProvider>
      <AuthProvider>
        <TenantProvider>
          <DrFlowAppContent />
        </TenantProvider>
      </AuthProvider>
    </ThemeProvider>
  );
}
