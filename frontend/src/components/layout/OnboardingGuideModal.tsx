import { useEffect, useState } from "react";
import {
  Building2,
  CalendarPlus,
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  HelpCircle,
  Megaphone,
  Sparkles,
  X,
} from "lucide-react";
import { Button } from "../ui/Button";

interface OnboardingGuideModalProps {
  open: boolean;
  onDismiss: () => void;
}

const GUIDE_STEPS = [
  {
    title: "به سامانه هوشمند DrFlow خوش آمدید",
    description:
      "DrFlow سامانه جامع نوبت‌دهی آنلاین، پیگیری مراجعین و افزایش بازگشت بیماران برای کلینیک‌ها و مطب‌هاست. در چند گام کوتاه با بخش‌های اصلی آشنا شوید.",
    icon: Sparkles,
    highlights: [
      "رزرو آنلاین نوبت برای مراجعین در چند ثانیه",
      "پنل اختصاصی برای هر کلینیک با امنیت و ایزوله‌سازی کامل اطلاعات",
      "یادآوری خودکار مراجعین و ارسال کمپین‌های تخفیف",
    ],
  },
  {
    title: "نوبت‌دهی آنلاین و پیگیری رزروها",
    description:
      "مراجعین می‌توانند بدون نیاز به ثبت‌نام قبلی وارد بخش «رزرو نوبت» شوند، کلینیک و خدمت مورد نظر را انتخاب کرده و نوبت خود را ثبت کنند.",
    icon: CalendarPlus,
    highlights: [
      "امکان تایید سریع شماره موبایل در لحظه ثبت نوبت",
      "پشتیبانی از پیش‌پرداخت آنلاین و اعمال کد تخفیف",
      "مشاهده و پیگیری وضعیت نوبت‌ها در بخش «رزروهای من»",
    ],
  },
  {
    title: "مدیریت کلینیک و برنامه هفتگی",
    description:
      "مدیران کلینیک می‌توانند از بخش «پنل کلینیک» یا «ثبت کلینیک»، سازمان خود را ایجاد کرده، خدمات قابل رزرو و برنامه هفتگی نوبت‌ها را مدیریت کنند.",
    icon: Building2,
    highlights: [
      "ثبت یک یا چند کلینیک اختصاصی برای هر حساب کاربری",
      "تعریف خدمات، مدت‌زمان ویزیت، هزینه و تنظیمات پیش‌پرداخت",
      "نمایش جدولی و هفتگی نوبت‌ها و ثبت دستی نوبت توسط پذیرش",
    ],
  },
  {
    title: "بازگشت مراجعین، کمپین تخفیف و پیامک‌ها",
    description:
      "برای جلوگیری از فراموشی نوبت‌ها، قوانین بازگشت تعریف کنید و برای زمان‌های خلوت کلینیک پیامک تخفیف همگانی بفرستید.",
    icon: Megaphone,
    highlights: [
      "ارسال خودکار یادآور و کد تخفیف بازگشت برای مراجعین",
      "ساخت کمپین تخفیف همگانی با پیش‌نمایش پیامک و گزارش رزروها",
      "امکان لغو دریافت پیامک توسط مراجعه‌کننده با لینک اختصاصی",
    ],
  },
];

export function OnboardingGuideModal({ open, onDismiss }: OnboardingGuideModalProps) {
  const [stepIndex, setStepIndex] = useState(0);

  useEffect(() => {
    if (open) {
      setStepIndex(0);
    }
  }, [open]);

  if (!open) return null;

  const currentStep = GUIDE_STEPS[stepIndex];
  const StepIcon = currentStep.icon;
  const isFirst = stepIndex === 0;
  const isLast = stepIndex === GUIDE_STEPS.length - 1;

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-background/80 p-4 backdrop-blur-sm"
      role="dialog"
      aria-modal="true"
      aria-labelledby="onboarding-guide-title"
      dir="rtl"
      onClick={(e) => {
        if (e.target === e.currentTarget) {
          onDismiss();
        }
      }}
    >
      <div className="w-full max-w-lg rounded-2xl border border-border bg-card p-6 text-card-foreground shadow-xl">
        {/* Header */}
        <div className="mb-5 flex items-start justify-between gap-3">
          <div className="flex items-center gap-3">
            <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-primary/15 text-primary">
              <StepIcon className="h-5 w-5" />
            </div>
            <div>
              <div className="flex items-center gap-2">
                <span className="inline-flex items-center gap-1 rounded-full bg-primary/10 px-2.5 py-0.5 text-[11px] font-semibold text-primary">
                  <HelpCircle className="h-3 w-3" />
                  راهنمای سامانه ({stepIndex + 1} از {GUIDE_STEPS.length})
                </span>
              </div>
              <h2
                id="onboarding-guide-title"
                className="mt-1 text-base font-extrabold text-foreground"
              >
                {currentStep.title}
              </h2>
            </div>
          </div>

          <button
            type="button"
            onClick={onDismiss}
            aria-label="بستن راهنما"
            className="rounded-lg p-1.5 text-muted-foreground transition-colors hover:bg-muted hover:text-foreground"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        {/* Body */}
        <div className="space-y-4">
          <p className="text-sm leading-7 text-muted-foreground">
            {currentStep.description}
          </p>

          <ul className="space-y-2.5 rounded-xl border border-border bg-muted/40 p-4">
            {currentStep.highlights.map((item) => (
              <li
                key={item}
                className="flex items-start gap-2.5 text-xs leading-6 text-foreground"
              >
                <CheckCircle2 className="mt-1 h-4 w-4 shrink-0 text-success" />
                <span>{item}</span>
              </li>
            ))}
          </ul>
        </div>

        {/* Stepper dots */}
        <div className="mt-5 flex items-center justify-center gap-1.5">
          {GUIDE_STEPS.map((s, idx) => (
            <button
              key={s.title}
              type="button"
              onClick={() => setStepIndex(idx)}
              aria-label={`گام ${idx + 1}`}
              className={`h-2 rounded-full transition-all duration-200 ${
                idx === stepIndex
                  ? "w-6 bg-primary"
                  : "w-2 bg-muted-foreground/30 hover:bg-muted-foreground/60"
              }`}
            />
          ))}
        </div>

        {/* Footer actions */}
        <div className="mt-6 flex flex-wrap items-center justify-between gap-2 border-t border-border pt-4">
          <Button type="button" variant="ghost" size="sm" onClick={onDismiss}>
            رد کردن راهنما
          </Button>

          <div className="flex items-center gap-2">
            {!isFirst && (
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={() => setStepIndex((prev) => Math.max(0, prev - 1))}
              >
                <ChevronRight className="h-4 w-4" />
                قبلی
              </Button>
            )}
            {isLast ? (
              <Button type="button" size="sm" onClick={onDismiss}>
                شروع استفاده از سامانه
              </Button>
            ) : (
              <Button
                type="button"
                size="sm"
                onClick={() =>
                  setStepIndex((prev) =>
                    Math.min(GUIDE_STEPS.length - 1, prev + 1)
                  )
                }
              >
                بعدی
                <ChevronLeft className="h-4 w-4" />
              </Button>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
