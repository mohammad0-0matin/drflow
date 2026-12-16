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
    navigate("/book");
  }

  function handleBusinessPanelClick() {
    if (isAuthenticated) {
      navigate("/panel");
    } else {
      navigate("/login?next=/panel");
    }
  }

  function getRoleHomePath(): { path: string; label: string } {
    if (user?.is_platform_admin) {
      return { path: "/admin", label: "ورود به پنل ادمین کل" };
    }
    if (user?.tenant_id) {
      return { path: "/panel", label: "ورود به پنل کلینیک من" };
    }
    return { path: "/my-bookings", label: "مشاهده رزروهای من" };
  }

  const roleAction = getRoleHomePath();

  return (
    <div className="flex flex-col gap-10">
      {/* Hero Section */}
      <section className="relative overflow-hidden rounded-2xl border border-border bg-card p-8 shadow-sm sm:p-14">
        <div className="mx-auto flex max-w-4xl flex-col items-center gap-7 text-center">
          <Badge variant="primary" className="px-4 py-1.5 text-sm">
            <Sparkles className="h-4 w-4" />
            سامانه هوشمند نوبت‌دهی و پیگیری مراجعین کلینیک‌ها
          </Badge>

          <h1 className="text-3xl font-extrabold leading-[1.35] tracking-tight text-foreground sm:text-5xl">
            مدیریت یکپارچه نوبت‌ها، یادآورهای هوشمند و افزایش بازگشت بیماران با{" "}
            <span className="text-primary">DrFlow</span>
          </h1>

          <p className="max-w-3xl text-base leading-8 text-muted-foreground sm:text-lg">
            مراجعین به‌سادگی در چند ثانیه نوبت خدمات کلینیک را رزرو می‌کنند و
            کسب‌وکارها با اشتراک فعال، پیگیری خودکار مراجعین و تحلیل دقیق
            بازگشت سرمایه درآمد خود را پایدار می‌سازند.
          </p>

          {/* Two Distinct Primary CTA Buttons */}
          <div className="flex w-full flex-col items-center justify-center gap-4 pt-2 sm:w-auto sm:flex-row">
            <Button
              size="lg"
              variant="primary"
              className="w-full sm:w-auto"
              onClick={handleCustomerBookingClick}
            >
              <CalendarPlus className="h-5 w-5" />
              رزرو نوبت (مشتریان)
              <ArrowLeft className="h-5 w-5" />
            </Button>

            <Button
              size="lg"
              variant="secondary"
              className="w-full border border-primary/30 sm:w-auto"
              onClick={handleBusinessPanelClick}
            >
              <Building2 className="h-5 w-5" />
              پنل کلینیک‌ها / ثبت کلینیک
            </Button>
          </div>

          {/* Authenticated Shortcut & Panel Switching */}
          {isAuthenticated && user && (
            <div className="mt-2 flex w-full max-w-3xl flex-col items-center justify-between gap-4 rounded-xl border border-primary/25 bg-accent/60 p-5 sm:flex-row">
              <div className="text-right">
                <p className="text-base font-bold text-foreground">
                  خوش آمدید، {user.full_name || user.phone}
                </p>
                <p className="mt-0.5 text-sm text-muted-foreground">
                  {user.is_platform_admin
                    ? "ادمین کل پلتفرم"
                    : user.tenant_name
                      ? `کلینیک متصل: ${user.tenant_name}`
                      : "حساب کاربری فعال"}
                </p>
              </div>
              <div className="flex flex-wrap items-center gap-2.5">
                <Button
                  size="sm"
                  variant="primary"
                  onClick={() => navigate(roleAction.path)}
                >
                  {roleAction.label}
                </Button>
                <Button
                  size="sm"
                  variant="outline"
                  onClick={() => navigate("/book")}
                >
                  <CalendarPlus className="h-4 w-4" />
                  رزرو نوبت
                </Button>
                <Button
                  size="sm"
                  variant="outline"
                  onClick={() => navigate("/my-bookings")}
                >
                  <ClipboardList className="h-4 w-4" />
                  نوبت‌های من
                </Button>
                {user.is_platform_admin && (
                  <Button
                    size="sm"
                    variant="outline"
                    onClick={() => navigate("/panel")}
                  >
                    <Shield className="h-4 w-4" />
                    پنل کلینیک
                  </Button>
                )}
              </div>
            </div>
          )}
        </div>
      </section>

      {/* Feature Highlights */}
      <section className="grid grid-cols-1 gap-6 md:grid-cols-3">
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2.5 text-lg">
              <CalendarCheck className="h-6 w-6 shrink-0 text-primary" />
              تجربه سریع مشتریان
            </CardTitle>
            <CardDescription className="leading-relaxed">
              ورود سریع با کد پیامکی یا رمز عبور و رزرو آنلاین نوبت
            </CardDescription>
          </CardHeader>
          <CardContent className="text-sm leading-7 text-muted-foreground">
            انتخاب کلینیک و خدمت، پرداخت امن پیش‌پرداخت در صورت نیاز مرکز و
            مشاهده وضعیت لحظه‌ای تمام رزروها در صفحه «رزروهای من».
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2.5 text-lg">
              <TrendingUp className="h-6 w-6 shrink-0 text-primary" />
              پیگیری هوشمند مراجعین
            </CardTitle>
            <CardDescription className="leading-relaxed">
              یادآوری خودکار پس از انجام نوبت و پیام جبرانی در صورت عدم حضور
            </CardDescription>
          </CardHeader>
          <CardContent className="text-sm leading-7 text-muted-foreground">
            پس از تکمیل هر نوبت، یادآور دوره‌ای به‌صورت خودکار زمان‌بندی می‌شود
            و در صورت عدم حضور مراجع، پیشنهاد بازگشت همراه با کد تخفیف ارسال
            می‌گردد.
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2.5 text-lg">
              <CreditCard className="h-6 w-6 shrink-0 text-primary" />
              پنل اختصاصی و امنیت کامل اطلاعات هر کلینیک
            </CardTitle>
            <CardDescription className="leading-relaxed">
              مدیریت مستقل خدمات، اشتراک و آمار عملکرد هر مجموعه
            </CardDescription>
          </CardHeader>
          <CardContent className="text-sm leading-7 text-muted-foreground">
            هر کلینیک پنل اختصاصی مدیریت خدمات، پیش‌پرداخت، تمدید اشتراک و
            گزارش بازگشت مراجعین را با تفکیک کامل اطلاعات در اختیار دارد.
          </CardContent>
        </Card>
      </section>
    </div>
  );
}
