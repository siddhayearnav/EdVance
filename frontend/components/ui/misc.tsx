import * as React from "react";
import { AlertTriangle, CheckCircle2, Info, XCircle } from "lucide-react";
import { cn } from "@/lib/utils";

export function Progress({ value, className }: { value: number; className?: string }) {
  return (
    <div className={cn("h-1.5 w-full overflow-hidden rounded-full bg-sage", className)} role="progressbar" aria-valuenow={value} aria-valuemin={0} aria-valuemax={100}>
      <div className="h-full rounded-full bg-primary transition-all" style={{ width: `${Math.max(0, Math.min(100, value))}%` }} />
    </div>
  );
}

export function Skeleton({ className }: { className?: string }) {
  return <div className={cn("animate-pulse rounded-md bg-muted", className)} />;
}

export function Separator({ className }: { className?: string }) {
  return <div className={cn("h-px w-full bg-border", className)} />;
}

const alertStyles = {
  info: { cls: "border-info/25 bg-info-well text-info", Icon: Info },
  success: { cls: "border-success/25 bg-success-well text-success", Icon: CheckCircle2 },
  warning: { cls: "border-warning/25 bg-warning-well text-warning", Icon: AlertTriangle },
  danger: { cls: "border-danger/25 bg-danger-well text-danger", Icon: XCircle },
};

export function Alert({ variant = "info", title, children, className }: { variant?: keyof typeof alertStyles; title?: string; children?: React.ReactNode; className?: string }) {
  const { cls, Icon } = alertStyles[variant];
  return (
    <div className={cn("flex gap-3 rounded-lg border px-4 py-3 text-sm", cls, className)} role="alert">
      <Icon className="mt-0.5 size-4 shrink-0" />
      <div className="space-y-1">
        {title && <p className="font-semibold">{title}</p>}
        {children && <div className="opacity-90">{children}</div>}
      </div>
    </div>
  );
}
