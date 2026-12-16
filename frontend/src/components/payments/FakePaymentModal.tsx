import { useState } from "react";
import { CreditCard, ShieldAlert, ShieldCheck, X } from "lucide-react";
import { GatewayConnectionError, gatewayApi } from "../../lib/api";
import { formatCurrencyToman } from "../../lib/format";
import type { PaymentTransaction, Subscription } from "../../lib/types";
import { Badge } from "../ui/Badge";
import { Button } from "../ui/Button";

export interface FakePaymentSuccessResult {
  gatewayRef: string;
  transaction?: PaymentTransaction;
  subscription?: Subscription | null;
}

interface FakePaymentModalProps {
  open: boolean;
  title: string;
  description: string;
  tenantId: string;
  tenantName: string;
  amount: string | number;
  transactionType: "subscription" | "appointment_prepayment";
  planId?: string;
  subscriptionId?: string;
  referenceId?: string;
  isDemoMode?: boolean;
  onSuccess: (result: FakePaymentSuccessResult) => void;
  onFailure?: (message: string) => void;
  onClose: () => void;
}

export function FakePaymentModal({
  open,
  title,
  description,
  tenantId,
  tenantName,
  amount,
  transactionType,
  planId,
  subscriptionId,
  referenceId,
  isDemoMode = false,
  onSuccess,
  onFailure,
  onClose,
}: FakePaymentModalProps) {
  const [submitting, setSubmitting] = useState<"success" | "failed" | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  if (!open) return null;

  async function handleSimulate(outcome: "success" | "failed") {
    setSubmitting(outcome);
    setErrorMsg(null);
    try {
      if (isDemoMode) {
        if (outcome === "failed") {
          const msg = "پرداخت شبیه‌سازی‌شده توسط کاربر لغو یا ناموفق اعلام شد.";
          setErrorMsg(msg);
          onFailure?.(msg);
          return;
        }
        onSuccess({
          gatewayRef: `SIM-${Math.floor(100000 + Math.random() * 900000)}`,
          subscription: null,
        });
        return;
      }

      const res = await gatewayApi.simulatePayment({
        tenant_id: tenantId,
        transaction_type: transactionType,
        status: outcome,
        amount: String(amount),
        plan_id: planId,
        subscription_id: subscriptionId,
        reference_id: referenceId,
      });

      if (outcome === "failed" || res.transaction.status === "failed") {
        const msg = `تراکنش با کد رهگیری ${res.transaction.gateway_ref} ناموفق ثبت شد.`;
        setErrorMsg(msg);
        onFailure?.(msg);
        return;
      }

      onSuccess({
        gatewayRef: res.transaction.gateway_ref,
        transaction: res.transaction,
        subscription: res.subscription,
      });
    } catch (err) {
      if (err instanceof GatewayConnectionError) {
        if (outcome === "failed") {
          const msg = "پرداخت در حالت دمو ناموفق ثبت شد.";
          setErrorMsg(msg);
          onFailure?.(msg);
          return;
        }
        onSuccess({
          gatewayRef: `SIM-${Math.floor(100000 + Math.random() * 900000)}`,
          subscription: null,
        });
        return;
      }
      setErrorMsg(err instanceof Error ? err.message : "خطا در پردازش درگاه پرداخت");
    } finally {
      setSubmitting(null);
    }
  }

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-background/80 p-4 backdrop-blur-sm transition-opacity duration-200"
      role="dialog"
      aria-modal="true"
      aria-labelledby="fake-payment-title"
      dir="rtl"
    >
      <div className="w-full max-w-md rounded-xl border border-border bg-card p-6 text-card-foreground shadow-xl transition-all duration-200">
        <div className="mb-4 flex items-start justify-between gap-3">
          <div className="flex items-center gap-2.5">
            <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-primary/15 text-primary">
              <CreditCard className="h-5 w-5" />
            </div>
            <div>
              <h2 id="fake-payment-title" className="text-base font-bold text-foreground">
                {title}
              </h2>
              <p className="text-xs text-muted-foreground">
                درگاه شبیه‌ساز پرداخت شاپرک / DrFlow Pay
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="بستن درگاه"
            className="rounded-md p-1 text-muted-foreground transition-colors hover:bg-muted hover:text-foreground"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="mb-4 flex flex-col gap-2.5 rounded-lg border border-border bg-muted/40 p-4 text-sm">
          <div className="flex items-center justify-between">
            <span className="text-muted-foreground">پذیرنده / سازمان:</span>
            <span className="font-semibold text-foreground">{tenantName}</span>
          </div>
          <div className="flex items-center justify-between">
            <span className="text-muted-foreground">بابت:</span>
            <Badge variant="primary">
              {transactionType === "subscription" ? "خرید / تمدید اشتراک" : "پیش‌پرداخت نوبت"}
            </Badge>
          </div>
          <div className="flex items-center justify-between border-t border-border pt-2">
            <span className="text-muted-foreground">مبلغ قابل پرداخت:</span>
            <span className="text-base font-extrabold text-primary">
              {formatCurrencyToman(amount)}
            </span>
          </div>
        </div>

        <p className="mb-4 text-xs leading-relaxed text-muted-foreground">
          {description}
        </p>

        {errorMsg && (
          <div className="mb-4 flex items-center gap-2 rounded-lg border border-destructive/30 bg-destructive/10 px-3 py-2 text-xs text-destructive">
            <ShieldAlert className="h-4 w-4 shrink-0" />
            <span>{errorMsg}</span>
          </div>
        )}

        <div className="flex flex-col gap-2 sm:flex-row">
          <Button
            type="button"
            className="flex-1"
            disabled={submitting !== null}
            onClick={() => void handleSimulate("success")}
          >
            <ShieldCheck className="h-4 w-4" />
            {submitting === "success" ? "در حال تایید..." : "پرداخت موفق"}
          </Button>
          <Button
            type="button"
            variant="destructive"
            className="flex-1"
            disabled={submitting !== null}
            onClick={() => void handleSimulate("failed")}
          >
            <ShieldAlert className="h-4 w-4" />
            {submitting === "failed" ? "در حال ثبت..." : "انصراف / ناموفق"}
          </Button>
        </div>
      </div>
    </div>
  );
}
