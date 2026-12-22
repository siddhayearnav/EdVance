import { Badge, type BadgeVariant } from "@/components/ui/badge";
import type { Payout } from "@/types";

const PAYOUT_STATUS: Record<Payout["status"], { label: string; variant: BadgeVariant }> = {
  scheduled: { label: "Scheduled", variant: "info" },
  released: { label: "Paid", variant: "success" },
  cancelled: { label: "Cancelled", variant: "neutral" },
};

export function PayoutBadge({ status }: { status: Payout["status"] }) {
  const s = PAYOUT_STATUS[status];
  return <Badge variant={s.variant}>{s.label}</Badge>;
}

export function paidTotal(payouts: Payout[]): number {
  return payouts.filter((p) => p.status === "released").reduce((sum, p) => sum + p.amount, 0);
}

export function nextPayout(payouts: Payout[]): Payout | undefined {
  return payouts.filter((p) => p.status === "scheduled").sort((a, b) => a.scheduled_date.localeCompare(b.scheduled_date))[0];
}
