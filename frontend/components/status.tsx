import { Badge, type BadgeVariant } from "@/components/ui/badge";
import { CheckCircle2, AlertTriangle, XCircle, Clock, HelpCircle, Loader2 } from "lucide-react";
import { cn } from "@/lib/utils";

const APP_STATUS: Record<string, { label: string; variant: BadgeVariant }> = {
  DRAFT: { label: "Draft", variant: "neutral" },
  SUBMITTED: { label: "Submitted", variant: "info" },
  PROCESSING: { label: "Processing", variant: "info" },
  INCOMPLETE: { label: "Action required", variant: "warning" },
  MANUAL_REVIEW: { label: "Manual review", variant: "purple" },
  QC_CLEARED: { label: "QC cleared", variant: "success" },
  ELIGIBILITY_ASSESSED: { label: "Eligibility assessed", variant: "info" },
  SANCTIONED: { label: "Sanctioned", variant: "success" },
  REJECTED: { label: "Rejected", variant: "danger" },
  WITHDRAWN: { label: "Withdrawn", variant: "neutral" },
};

export const APP_STATUS_OPTIONS = Object.entries(APP_STATUS).map(([value, v]) => ({ value, label: v.label }));

export function AppStatusBadge({ status }: { status: string }) {
  const s = APP_STATUS[status] || { label: status, variant: "neutral" as BadgeVariant };
  return <Badge variant={s.variant}>{s.label}</Badge>;
}

const QC: Record<string, { variant: BadgeVariant; Icon: typeof CheckCircle2 }> = {
  PASS: { variant: "success", Icon: CheckCircle2 },
  REVIEW: { variant: "purple", Icon: AlertTriangle },
  INCOMPLETE: { variant: "warning", Icon: XCircle },
  PROCESSING: { variant: "info", Icon: Loader2 },
  PENDING: { variant: "neutral", Icon: Clock },
};

export function QCBadge({ status, className }: { status: string; className?: string }) {
  const s = QC[status] || { variant: "neutral" as BadgeVariant, Icon: HelpCircle };
  return (
    <Badge variant={s.variant} className={className}>
      <s.Icon className={cn("size-3", status === "PROCESSING" && "animate-spin")} />
      {status === "PENDING" ? "Not run" : status}
    </Badge>
  );
}

const SEV: Record<string, BadgeVariant> = { info: "neutral", low: "info", medium: "warning", high: "danger", critical: "danger" };
export function SeverityBadge({ severity }: { severity: string }) {
  return <Badge variant={SEV[severity] || "neutral"} className="capitalize">{severity}</Badge>;
}

const CHECK: Record<string, { variant: BadgeVariant; label: string }> = {
  pass: { variant: "success", label: "Pass" },
  fail: { variant: "danger", label: "Fail" },
  warn: { variant: "warning", label: "Warning" },
  unresolved: { variant: "purple", label: "Unresolved" },
  passed: { variant: "success", label: "Passed" },
  failed: { variant: "danger", label: "Failed" },
  not_applicable: { variant: "neutral", label: "N/A" },
};
export function CheckBadge({ status }: { status: string }) {
  const s = CHECK[status] || { variant: "neutral" as BadgeVariant, label: status };
  return <Badge variant={s.variant}>{s.label}</Badge>;
}

export function ConfidencePill({ value }: { value: number | null | undefined }) {
  if (value === null || value === undefined) return <span className="text-xs text-muted-foreground">—</span>;
  const pct = Math.round(value * 100);
  const color = pct >= 85 ? "bg-emerald-500" : pct >= 60 ? "bg-amber-500" : "bg-red-500";
  return (
    <span className="inline-flex items-center gap-1.5 text-xs tabular text-muted-foreground" title={`Confidence ${pct}%`}>
      <span className="relative h-1.5 w-10 overflow-hidden rounded-full bg-muted">
        <span className={cn("absolute inset-y-0 left-0 rounded-full", color)} style={{ width: `${pct}%` }} />
      </span>
      {pct}%
    </span>
  );
}
