import type { HTMLAttributes, ReactNode } from "react";

export type BadgeVariant =
  | "default"
  | "primary"
  | "success"
  | "warning"
  | "destructive"
  | "muted";

interface BadgeProps extends HTMLAttributes<HTMLSpanElement> {
  variant?: BadgeVariant;
  children: ReactNode;
}

const BADGE_CLASSES: Record<BadgeVariant, string> = {
  default: "border border-border bg-secondary text-secondary-foreground",
  primary: "bg-primary/15 text-primary border border-primary/25",
  success: "bg-success/15 text-success border border-success/30",
  warning: "bg-warning/15 text-warning border border-warning/30",
  destructive: "bg-destructive/15 text-destructive border border-destructive/30",
  muted: "bg-muted text-muted-foreground border border-border",
};

export function Badge({
  variant = "default",
  className = "",
  children,
  ...props
}: BadgeProps) {
  return (
    <span
      className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-xs font-medium ${BADGE_CLASSES[variant]} ${className}`}
      {...props}
    >
      {children}
    </span>
  );
}

export function statusBadgeVariant(status: string): BadgeVariant {
  switch (status) {
    case "active":
    case "sent":
    case "delivered":
    case "converted":
    case "completed":
    case "success":
    case "ok":
      return "success";
    case "trial":
    case "pending":
    case "queued":
    case "booked":
    case "demo":
      return "primary";
    case "paused":
    case "suspended":
    case "no_show":
      return "warning";
    case "failed":
    case "blocked":
    case "cancelled":
    case "expired":
    case "dropped":
    case "unreachable":
      return "destructive";
    default:
      return "muted";
  }
}
