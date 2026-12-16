export function formatPersianNumber(value: number | string): string {
  const num = typeof value === "string" ? Number(value) : value;
  if (Number.isNaN(num)) return String(value);
  return new Intl.NumberFormat("fa-IR").format(num);
}

export function formatCurrencyToman(value: number | string): string {
  return `${formatPersianNumber(value)} تومان`;
}

export function formatPersianDateTime(iso: string | null | undefined): string {
  if (!iso) return "—";
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  return new Intl.DateTimeFormat("fa-IR", {
    year: "numeric",
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  }).format(date);
}

export const STATUS_LABELS: Record<string, string> = {
  trial: "آزمایشی",
  active: "فعال",
  suspended: "تعلیق‌شده",
  expired: "منقضی‌شده",
  pending: "در انتظار سررسید",
  queued: "در صف ارسال",
  sent: "ارسال‌شده",
  delivered: "تحویل‌شده",
  converted: "بازگشت موفق",
  cancelled: "لغوشده",
  paused: "متوقف‌شده",
  dropped: "رهاشده (توقف ارسال)",
  booked: "رزروشده",
  completed: "تکمیل‌شده",
  no_show: "عدم حضور",
  success: "موفق",
  failed: "ناموفق",
  blocked: "مسدودشده",
  platform_admin: "ادمین کل پلتفرم",
  tenant_owner: "مالک کسب‌وکار",
  customer: "مشتری / مراجع",
  clinic: "کلینیک و مطب",
  dental: "دندان‌پزشکی",
  beauty_salon: "کلینیک زیبایی",
  admin: "ادمین سازمان",
  manager: "مدیر",
  staff: "اپراتور / کارشناس",
  viewer: "مشاهده‌گر",
  sms: "پیامک",
  email: "ایمیل",
  push: "پوش",
  in_app: "درون‌برنامه‌ای",
  checkup: "چکاپ دوره‌ای",
  beauty: "زیبایی",
  post_visit: "پیگیری پس از مراجعه",
  seasonal: "فصلی",
  other: "سایر / جبرانی",
};

export function translateLabel(key: string): string {
  return STATUS_LABELS[key] ?? key;
}
