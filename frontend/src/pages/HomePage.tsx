import {
  ArrowLeft,
  Building2,
  CalendarCheck,
  CalendarPlus,
  ClipboardList,
  CreditCard,
  Shield,
  Sparkles,
  TrendingUp,
} from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { translateLabel } from "../lib/format";
import { navigate } from "../lib/router";
import { Badge } from "../components/ui/Badge";
import { Button } from "../components/ui/Button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "../components/ui/Card";

export function HomePage() {
  const { user, isAuthenticated } = useAuth();

  function handleCustomerBookingClick() {
    if (isAuthenticated) {
      navigate("/book");
    } else {
      navigate("/login?next=/book");
    }
  }

  function handleBusinessPanelClick() {
    if (user?.role === "tenant_owner" || user?.role === "platform_admin") {
      navigate("/panel");
    } else if (isAuthenticated) {
      navigate("/register?role=tenant_owner&next=/panel");
    } else {
      navigate("/login?role=tenant_owner&next=/panel");
    }
  }

  function getRoleHomePath(): { path: string; label: string } {
    if (user?.role === "platform_admin") {
      return { path: "/admin", label: "ورود به پنل ادمین کل" };
    }
    if (user?.role === "tenant_owner") {
      return { path: "/panel", label: "ورود به پنل کسب‌وکار من" };
    }
    return { path: "/my-bookings", label: "مشاهده رزروهای من" };
  }

  const roleAction = getRoleHomePath();

  return (
    <div className="flex flex-col gap-8">
      {/* Hero Section */}
      <section className="relative overflow-hidden rounded-2xl border border-border bg-card p-6 shadow-sm sm:p-10">
        <div className="mx-auto flex max-w-4xl flex-col items-center gap-6 text-center">
          <Badge variant="primary" className="px-3 py-1 text-xs">
            <Sparkles className="h-3.5 w-3.5" />
            سامانه هوشمند نوبت‌دهی و پیگیری مراجعین کلینیک‌ها
          </Badge>

          <h1 className="text-3xl font-extrabold leading-tight tracking-tight text-foreground sm:text-4xl">
            مدیریت یکپارچه نوبت‌ها، یادآورهای هوشمند و افزایش بازگشت بیماران با{" "}
            <span className="text-primary">DrFlow</span>
          </h1>

          <p className="max-w-2xl text-sm leading-relaxed text-muted-foreground sm:text-base">
            مراجعین به‌سادگی در چند ثانیه نوبت خدمات کلینیک را رزرو می‌کنند و
            کسب‌وکارها با اشتراک فعال، پیگیری خودکار مراجعین و تحلیل دقیق
            بازگشت سرمایه درآمد خود را پایدار می‌سازند.
          </p>

          {/* Two Distinct Primary CTA Buttons */}
          <div className="flex w-full flex-col items-center justify-center gap-3 pt-2 sm:w-auto sm:flex-row">
            <Button
              size="lg"
              variant="primary"
              className="w-full px-7 py-3 text-base sm:w-auto"
              onClick={handleCustomerBookingClick}
            >
              <CalendarPlus className="h-5 w-5" />
              رزرو نوبت (مشتریان)
              <ArrowLeft className="h-4 w-4" />
            </Button>

            <Button
              size="lg"
              variant="secondary"
              className="w-full border border-primary/30 px-7 py-3 text-base sm:w-auto"
              onClick={handleBusinessPanelClick}
            >
              <Building2 className="h-5 w-5" />
              پنل کسب‌وکارها (دریافت اشتراک و مدیریت)
            </Button>
          </div>

          {/* Authenticated Shortcut & Role Switching */}
          {isAuthenticated && user && (
            <div className="mt-2 flex w-full max-w-2xl flex-col items-center justify-between gap-3 rounded-xl border border-primary/25 bg-accent/60 p-4 sm:flex-row">
              <div className="text-right">
                <p className="text-sm font-bold text-foreground">
                  خوش آمدید، {user.full_name || user.phone}
                </p>
                <p className="text-xs text-muted-foreground">
                  نقش فعال: {translateLabel(user.role)}
                  {user.tenant_name ? ` • ${user.tenant_name}` : ""}
                </p>
              </div>
              <div className="flex flex-wrap items-center gap-2">
                <Button
                  size="sm"
                  variant="primary"
                  onClick={() => navigate(roleAction.path)}
                >
                  {roleAction.label}
                </Button>
                {(user.role === "tenant_owner" ||
                  user.role === "platform_admin") && (
                  <>
                    <Button
                      size="sm"
                      variant="outline"
                      onClick={() => navigate("/book")}
                    >
                      <CalendarPlus className="h-3.5 w-3.5" />
                      رزرو به‌عنوان مشتری
                    </Button>
                    <Button
                      size="sm"
                      variant="outline"
                      onClick={() => navigate("/my-bookings")}
                    >
                      <ClipboardList className="h-3.5 w-3.5" />
                      نوبت‌های من
                    </Button>
                  </>
                )}
                {user.role === "platform_admin" && (
                  <Button
                    size="sm"
                    variant="outline"
                    onClick={() => navigate("/panel")}
                  >
                    <Shield className="h-3.5 w-3.5" />
                    پنل کسب‌وکار
                  </Button>
                )}
              </div>
            </div>
          )}
        </div>
      </section>

      {/* Feature Highlights */}
      <section className="grid grid-cols-1 gap-4 md:grid-cols-3">
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-base">
              <CalendarCheck className="h-5 w-5 text-primary" />
              تجربه سریع مشتریان
            </CardTitle>
            <CardDescription>
              ورود سریع با کد پیامکی یا رمز عبور و رزرو آنلاین نوبت
            </CardDescription>
          </CardHeader>
          <CardContent className="text-xs leading-relaxed text-muted-foreground">
            انتخاب کلینیک و خدمت، پرداخت امن پیش‌پرداخت در صورت نیاز مرکز و
            مشاهده وضعیت لحظه‌ای تمام رزروها در صفحه «رزروهای من».
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-base">
              <TrendingUp className="h-5 w-5 text-primary" />
              پیگیری هوشمند مراجعین
            </CardTitle>
            <CardDescription>
              یادآوری خودکار پس از انجام نوبت و پیام جبرانی در صورت عدم حضور
            </CardDescription>
          </CardHeader>
          <CardContent className="text-xs leading-relaxed text-muted-foreground">
            پس از تکمیل هر نوبت، یادآور دوره‌ای به‌صورت خودکار زمان‌بندی می‌شود
            و در صورت عدم حضور مراجع، پیشنهاد بازگشت همراه با کد تخفیف ارسال
            می‌گردد.
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-base">
              <CreditCard className="h-5 w-5 text-primary" />
              پنل اختصاصی و امنیت کامل اطلاعات هر کلینیک
            </CardTitle>
            <CardDescription>
              مدیریت مستقل خدمات، اشتراک و آمار عملکرد هر مجموعه
            </CardDescription>
          </CardHeader>
          <CardContent className="text-xs leading-relaxed text-muted-foreground">
            هر کلینیک پنل اختصاصی مدیریت خدمات، پیش‌پرداخت، تمدید اشتراک و
            گزارش بازگشت مراجعین را با تفکیک کامل اطلاعات در اختیار دارد.
          </CardContent>
        </Card>
      </section>
    </div>
  );
}
