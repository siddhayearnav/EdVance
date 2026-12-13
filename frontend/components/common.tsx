import * as React from "react";
import { Card } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/misc";
import { cn } from "@/lib/utils";
import type { LucideIcon } from "lucide-react";
import { Inbox } from "lucide-react";

export function PageHeader({ title, description, actions, children, eyebrow }: { title: string; description?: React.ReactNode; actions?: React.ReactNode; children?: React.ReactNode; eyebrow?: string }) {
  return (
    <div className="mb-6 flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
      <div className="min-w-0">
        {eyebrow && <p className="mb-1.5 text-sm font-bold text-brass">{eyebrow}</p>}
        <h1 className="font-display text-[28px] leading-tight font-extrabold tracking-[-.055em] text-foreground sm:text-[34px]">{title}</h1>
        {description && <div className="mt-1.5 text-sm text-muted-foreground">{description}</div>}
        {children}
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
    </div>
  );
}

export function StatCard({ label, value, hint, icon: Icon, tone = "default" }: { label: string; value: React.ReactNode; hint?: React.ReactNode; icon?: LucideIcon; tone?: "default" | "success" | "warning" | "danger" | "info" }) {
  const tones = { default: "bg-raised text-soft", success: "bg-success-well text-success", warning: "bg-warning-well text-warning", danger: "bg-danger-well text-danger", info: "bg-info-well text-info" };
  return (
    <Card className="p-4 sm:p-5">
      <div className="flex items-center gap-2.5">
        {Icon && (
          <span className={cn("grid size-9 shrink-0 place-items-center rounded-[9px]", tones[tone])}>
            <Icon className="size-[18px]" />
          </span>
        )}
        <p className="text-sm font-bold text-muted-foreground">{label}</p>
      </div>
      <p className="mt-2.5 font-display text-[26px] leading-tight font-extrabold tracking-[-.055em] tabular text-foreground xl:text-[29px]">{value}</p>
      {hint && <p className="mt-1 text-sm text-muted-foreground">{hint}</p>}
    </Card>
  );
}

export function EmptyState({ title, description, action, icon: Icon = Inbox }: { title: string; description?: string; action?: React.ReactNode; icon?: LucideIcon }) {
  return (
    <div className="flex flex-col items-center justify-center gap-2 px-6 py-12 text-center">
      <div className="grid size-12 place-items-center rounded-xl border border-line bg-raised text-brass">
        <Icon className="size-5" />
      </div>
      <p className="font-display text-lg font-extrabold tracking-[-.035em]">{title}</p>
      {description && <p className="max-w-sm text-sm text-muted-foreground">{description}</p>}
      {action && <div className="mt-2">{action}</div>}
    </div>
  );
}

export function LoadingBlock({ rows = 4 }: { rows?: number }) {
  return (
    <div className="space-y-3 p-2">
      {Array.from({ length: rows }).map((_, i) => (
        <Skeleton key={i} className="h-10 w-full" />
      ))}
    </div>
  );
}

export function KeyValue({ items, cols = 2 }: { items: [string, React.ReactNode][]; cols?: 1 | 2 | 3 }) {
  const grid = { 1: "sm:grid-cols-1", 2: "sm:grid-cols-2", 3: "sm:grid-cols-3" }[cols];
  return (
    <dl className={cn("grid grid-cols-1 gap-x-6 gap-y-3", grid)}>
      {items.map(([k, v]) => (
        <div key={k} className="min-w-0">
          <dt className="text-xs font-medium text-muted-foreground">{k}</dt>
          <dd className="mt-0.5 break-words text-sm text-foreground">{v ?? "—"}</dd>
        </div>
      ))}
    </dl>
  );
}

export function ErrorText({ children }: { children?: React.ReactNode }) {
  if (!children) return null;
  return <p className="rounded-lg border border-danger/30 bg-danger-well px-3 py-2.5 text-sm text-danger">{children}</p>;
}

export function Pagination({ page, pageSize, total, onPage }: { page: number; pageSize: number; total: number; onPage: (p: number) => void }) {
  const pages = Math.max(1, Math.ceil(total / pageSize));
  return (
    <div className="flex items-center justify-between border-t px-4 py-3 text-sm text-muted-foreground">
      <span>
        {total === 0 ? "No results" : `${(page - 1) * pageSize + 1}–${Math.min(page * pageSize, total)} of ${total}`}
      </span>
      <div className="flex gap-2">
        <button className="min-h-9 rounded-lg border border-line bg-raised px-3 font-bold text-foreground hover:bg-line disabled:opacity-40" disabled={page <= 1} onClick={() => onPage(page - 1)}>Previous</button>
        <button className="min-h-9 rounded-lg border border-line bg-raised px-3 font-bold text-foreground hover:bg-line disabled:opacity-40" disabled={page >= pages} onClick={() => onPage(page + 1)}>Next</button>
      </div>
    </div>
  );
}
