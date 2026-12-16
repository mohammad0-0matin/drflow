import { useState, type FormEvent } from "react";
import { CheckCircle2, KeyRound } from "lucide-react";
import { useAuth } from "../../context/AuthContext";
import { Button } from "../ui/Button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "../ui/Card";
import { Input } from "../ui/Input";

export function SetPasswordCard() {
  const { user, setPassword } = useAuth();
  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [loading, setLoading] = useState(false);
  const [feedback, setFeedback] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setFeedback(null);
    setErrorMsg(null);

    if (newPassword.trim().length < 6) {
      setErrorMsg("رمز عبور باید حداقل ۶ کاراکتر باشد.");
      return;
    }
    if (newPassword !== confirmPassword) {
      setErrorMsg("تکرار رمز عبور مطابقت ندارد.");
      return;
    }

    setLoading(true);
    try {
      const msg = await setPassword(newPassword);
      setFeedback(msg);
      setNewPassword("");
      setConfirmPassword("");
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "خطا در ثبت رمز عبور");
    } finally {
      setLoading(false);
    }
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2">
          <KeyRound className="h-4 w-4 text-primary" />
          {user?.has_password ? "تغییر رمز عبور حساب" : "تعیین رمز عبور برای ورود سریع"}
        </CardTitle>
        <CardDescription>
          با تعیین رمز عبور، در مراجعه‌های بعدی می‌توانید علاوه بر کد یکبارمصرف (OTP)، با شماره تماس و رمز عبور وارد شوید.
        </CardDescription>
      </CardHeader>
      <CardContent>
        <form onSubmit={handleSubmit} className="flex flex-col gap-3">
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <Input
              type="password"
              dir="ltr"
              placeholder="رمز عبور جدید (حداقل ۶ کاراکتر)"
              value={newPassword}
              onChange={(e) => setNewPassword(e.target.value)}
              required
            />
            <Input
              type="password"
              dir="ltr"
              placeholder="تکرار رمز عبور جدید"
              value={confirmPassword}
              onChange={(e) => setConfirmPassword(e.target.value)}
              required
            />
          </div>
          <div>
            <Button type="submit" size="sm" disabled={loading}>
              {loading ? "در حال ثبت..." : "ذخیره رمز عبور"}
            </Button>
          </div>
          {feedback && (
            <div className="flex items-center gap-2 rounded-lg border border-success/30 bg-success/10 px-3 py-2 text-xs text-success">
              <CheckCircle2 className="h-4 w-4 shrink-0" />
              <span>{feedback}</span>
            </div>
          )}
          {errorMsg && (
            <div className="rounded-lg border border-destructive/30 bg-destructive/10 px-3 py-2 text-xs text-destructive">
              {errorMsg}
            </div>
          )}
        </form>
      </CardContent>
    </Card>
  );
}
