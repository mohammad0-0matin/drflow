import { driver, type DriveStep } from "driver.js";
import "driver.js/dist/driver.css";

export interface ProductTourStep extends DriveStep {
  element: string;
}

const ALL_TOUR_STEPS: ProductTourStep[] = [
  {
    element: '[data-tour="panel-clinic-selector"]',
    popover: {
      title: "انتخاب و ثبت کلینیک فعال",
      description:
        "اگر چند کلینیک یا مطب دارید، از اینجا کلینیک فعال را انتخاب کنید یا کلینیک جدید بسازید.",
      side: "bottom",
      align: "start",
    },
  },
  {
    element: '[data-tour="panel-tab-overview"]',
    popover: {
      title: "داشبورد و وضعیت اشتراک",
      description:
        "در این بخش مصرف سهمیه پیامک، تاریخ انقضای اشتراک و آمار بازگشت مراجعین را مشاهده می‌کنید.",
      side: "bottom",
      align: "start",
    },
  },
  {
    element: '[data-tour="panel-tab-appointments"]',
    popover: {
      title: "نوبت‌های رزروشده و تقویم هفتگی",
      description:
        "برنامه هفتگی کلینیک را به صورت جدولی ببینید، نوبت جدید ثبت کنید یا وضعیت ویزیت مراجعین را تغییر دهید.",
      side: "bottom",
      align: "start",
    },
  },
  {
    element: '[data-tour="panel-tab-services"]',
    popover: {
      title: "خدمات قابل رزرو و پیش‌پرداخت",
      description:
        "خدمات کلینیک، هزینه ویزیت، بازه یادآور خودکار و تنظیمات پیش‌پرداخت آنلاین را اینجا مدیریت کنید.",
      side: "bottom",
      align: "start",
    },
  },
  {
    element: '[data-tour="panel-tab-retention"]',
    popover: {
      title: "قوانین بازگشت و یادآورها",
      description:
        "قوانین یادآوری پس از ویزیت را تعریف کنید و زمان‌بندی‌های سررسیدشده را برای ارسال پیامک پردازش نمایید.",
      side: "bottom",
      align: "start",
    },
  },
  {
    element: '[data-tour="panel-tab-campaigns"]',
    popover: {
      title: "کمپین‌های تخفیف همگانی",
      description:
        "برای پر کردن زمان‌های خلوت کلینیک، کد تخفیف بسازید و به تمام مراجعه‌کنندگان فعال پیامک بفرستید.",
      side: "bottom",
      align: "start",
    },
  },
  {
    element: '[data-tour="panel-tab-notifications"]',
    popover: {
      title: "اعلان‌های سازمان و وضعیت تحویل",
      description:
        "صف ارسال پیامک‌ها، لاگ تحویل به مخاطبان و لیست افراد لغوکرده را در این بخش پیگیری کنید.",
      side: "bottom",
      align: "start",
    },
  },
  {
    element: '[data-tour="panel-main-action"]',
    popover: {
      title: "شروع سریع و مدیریت اشتراک",
      description:
        "از این بخش می‌توانید پلن اشتراک مناسب کلینیک خود را فعال یا تمدید کنید تا سهمیه پیامک شما شارژ شود.",
      side: "top",
      align: "center",
    },
  },
  {
    element: '[data-tour="nav-panel"]',
    popover: {
      title: "پنل مدیریت کلینیک",
      description:
        "برای ثبت کلینیک جدید یا مدیریت نوبت‌ها، خدمات، یادآورها و کمپین‌های تخفیف وارد این بخش شوید.",
      side: "bottom",
      align: "start",
    },
  },
  {
    element: '[data-tour="nav-book"]',
    popover: {
      title: "رزرو آنلاین نوبت",
      description:
        "مراجعین می‌توانند از این بخش کلینیک و خدمت مورد نظر را انتخاب کرده و نوبت خود را آنلاین ثبت کنند.",
      side: "bottom",
      align: "start",
    },
  },
  {
    element: '[data-tour="nav-my-bookings"]',
    popover: {
      title: "رزروهای من",
      description:
        "تاریخچه نوبت‌های ثبت‌شده، وضعیت پیش‌پرداخت و زمان مراجعه خود را در این بخش پیگیری کنید.",
      side: "bottom",
      align: "start",
    },
  },
  {
    element: '[data-tour="nav-unsubscribe"]',
    popover: {
      title: "مدیریت دریافت پیامک",
      description:
        "مراجعین در صورت تمایل می‌توانند با کد اختصاصی یا شماره تماس، دریافت پیامک‌های یادآور را لغو کنند.",
      side: "bottom",
      align: "start",
    },
  },
  {
    element: '[data-tour="header-profile"]',
    popover: {
      title: "پروفایل من و تنظیم رمز عبور",
      description:
        "از اینجا نام حساب کاربری خود را ویرایش کنید یا رمز عبور ثابت برای ورودهای بعدی تنظیم نمایید.",
      side: "bottom",
      align: "end",
    },
  },
];

export function getTourStorageKey(userId?: string | null): string {
  return userId ? `drflow_guide_dismissed_${userId}` : "drflow_guide_dismissed_guest";
}

export function hasSeenProductTour(userId?: string | null): boolean {
  try {
    return localStorage.getItem(getTourStorageKey(userId)) === "true";
  } catch {
    return false;
  }
}

export function markProductTourSeen(userId?: string | null): void {
  try {
    localStorage.setItem(getTourStorageKey(userId), "true");
  } catch {
    // ignore storage errors
  }
}

export function startProductTour(options?: {
  onComplete?: () => void;
}): ReturnType<typeof driver> | null {
  const availableSteps = ALL_TOUR_STEPS.filter((step) => {
    try {
      return document.querySelector(step.element) !== null;
    } catch {
      return false;
    }
  });

  if (availableSteps.length === 0) {
    options?.onComplete?.();
    return null;
  }

  const isJsdom =
    typeof navigator !== "undefined" && navigator.userAgent.includes("jsdom");

  const instance = driver({
    showProgress: true,
    animate: !isJsdom,
    allowClose: true,
    overlayOpacity: 0.65,
    stagePadding: 8,
    stageRadius: 12,
    nextBtnText: "بعدی",
    prevBtnText: "قبلی",
    doneBtnText: "پایان",
    progressText: "{{current}} از {{total}}",
    popoverClass: "drflow-driver-popover",
    steps: availableSteps,
    onDestroyed: () => {
      options?.onComplete?.();
    },
  });

  instance.drive();
  return instance;
}
