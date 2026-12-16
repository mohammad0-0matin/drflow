import { useEffect, useState, type FormEvent } from "react";
import { CheckCircle2, KeyRound, Phone, User, X } from "lucide-react";
import { useAuth } from "../../context/AuthContext";
import { Badge } from "../ui/Badge";
import { Button } from "../ui/Button";
import { Input } from "../ui/Input";

interface ProfileModalProps {
  open: boolean;
  onClose: () => void;
}

export function ProfileModal({ open, onClose }: ProfileModalProps) {
  const { user, updateProfile } = useAuth();

  const [fullName, setFullName] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [saving, setSaving] = useState(false);
  const [feedback, setFeedback] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  useEffect(() => {
    if (open && user) {
      setFullName(user.full_name || "");
      setPassword("");
      setConfirmPassword("");
      setFeedback(null);
      setErrorMsg(null);
    }
  }, [open, user]);

  if (!open || !user) return null;

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setFeedback(null);
    setErrorMsg(null);

    const trimmedName = fullName.trim();
    if (!trimmedName) {
      setErrorMsg("نام و نام خانوادگی نمی‌تواند خالی باشد.");
      return;
    }

    if (password || confirmPassword) {
      if (password.length < 6) {
        setErrorMsg("رمز عبور باید حداقل ۶ کاراکتر باشد.");
        return;
      }
      if (password !== confirmPassword) {
        setErrorMsg("رمز عبور و تکرار آن یکسان نیستند.");
        return;
      }
    }

    setSaving(true);
    try {
      await updateProfile({
        full_name: trimmedName,
        ...(password ? { password } : {}),
      });
      setPassword("");
      setConfirmPassword("");
      setFeedback("اطلاعات پروفایل با موفقیت ذخیره شد.");
    } catch (err) {
      setErrorMsg(
        err instanceof Error ? err.message : "خطا در ذخیره اطلاعات پروفایل"
      );
    } finally {
      setSaving(false);
    }
  }

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4 backdrop-blur-xs"
      role="dialog"
      aria-modal="true"
      aria-labelledby="profile-modal-title"
    >
      <div className="w-full max-w-md rounded-2xl border border-border bg-card p-6 shadow-xl">
        <div className="flex items-center justify-between border-b border-border pb-4">
          <div className="flex items-center gap-2.5">
            <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-primary/10 text-primary">
              <User className="h-5 w-5" />
            </div>
            <div>
              <h2
                id="profile-modal-title"
                className="text-lg font-extrabold text-foreground"
              >
                پروفایل من
              </h2>
              <p className="text-xs text-muted-foreground">
                مشاهده شماره موبایل، ویرایش نام و تعیین رمز عبور
              </p>
            </div>
          </div>
          <Button
            type="button"
            variant="ghost"
            size="sm"
            onClick={onClose}
            aria-label="بستن پنجره پروفایل"
          >
            <X className="h-4 w-4" />
          </Button>
        </div>

        <form onSubmit={handleSubmit} className="mt-5 flex flex-col gap-4">
          <div className="flex flex-col gap-1.5">
            <label className="flex items-center gap-1.5 text-xs font-semibold text-muted-foreground">
              <Phone className="h-3.5 w-3.5" />
              شماره موبایل
            </label>
            <Input value={user.phone} dir="ltr" disabled readOnly />
          </div>

          <div className="flex flex-col gap-1.5">
            <label
              htmlFor="profile-full-name"
              className="text-xs font-semibold text-foreground"
            >
              نام و نام خانوادگی
            </label>
            <Input
              id="profile-full-name"
              placeholder="نام و نام خانوادگی"
              value={fullName}
              onChange={(e) => setFullName(e.target.value)}
              required
            />
          </div>

          <div className="rounded-xl border border-border bg-muted/30 p-4">
            <div className="mb-3 flex items-center justify-between gap-2">
              <span className="flex items-center gap-1.5 text-sm font-bold text-foreground">
                <KeyRound className="h-4 w-4 text-primary" />
                تعیین / تغییر رمز عبور
              </span>
              <Badge variant={user.has_password ? "success" : "warning"}>
                {user.has_password ? "رمز تنظیم شده" : "بدون رمز عبور"}
              </Badge>
            </div>
            <p className="mb-3 text-xs text-muted-foreground">
              برای ورود سریع‌تر در مراجعات بعدی با شماره موبایل و رمز عبور، رمز جدید خود را وارد کنید.
            </p>
            <div className="flex flex-col gap-3">
              <Input
                type="password"
                dir="ltr"
                placeholder="رمز عبور جدید (حداقل ۶ کاراکتر)"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
              />
              <Input
                type="password"
                dir="ltr"
                placeholder="تکرار رمز عبور جدید"
                value={confirmPassword}
                onChange={(e) => setConfirmPassword(e.target.value)}
              />
            </div>
          </div>

          {feedback && (
            <div className="flex items-center gap-2 rounded-lg border border-success/40 bg-success/10 p-3 text-sm text-foreground">
              <CheckCircle2 className="h-4 w-4 shrink-0 text-success" />
              <span>{feedback}</span>
            </div>
          )}

          {errorMsg && (
            <div className="rounded-lg border border-destructive/40 bg-destructive/10 p-3 text-sm text-destructive">
              {errorMsg}
            </div>
          )}

          <div className="flex items-center justify-end gap-2 pt-1">
            <Button type="button" variant="outline" onClick={onClose}>
              بستن
            </Button>
            <Button type="submit" disabled={saving}>
              {saving ? "در حال ذخیره..." : "ذخیره تغییرات پروفایل"}
            </Button>
          </div>
        </form>
      </div>
    </div>
  );
}
