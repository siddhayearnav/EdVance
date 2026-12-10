"use client";
import Link from "next/link";
import { ArrowRight, ClipboardList, Gavel, Inbox, Scale, ShieldCheck } from "lucide-react";
import { Button } from "@/components/ui/button";
import { PageHeader, StatCard } from "@/components/common";
import { ApplicationsTable } from "@/components/manager/applications-table";
import { AnalyticsDashboard } from "@/components/shared/analytics-dashboard";
import { useApi } from "@/hooks/use-api";
import { useAuth } from "@/lib/auth";

interface MgrOverview { assigned_by_status: Record<string, number>; assigned_total: number; unassigned_in_queue: number; max_active_assignments: number; can_record_decisions: boolean }

export default function ManagerOverview() {
  const { user } = useAuth();
  const { data } = useApi<MgrOverview>("/managers/me/overview");
  const s = data?.assigned_by_status || {};
  return (
    <>
      <PageHeader title={`Good day, ${user?.full_name.split(" ")[0]}`} description={data ? `${data.assigned_total} of ${data.max_active_assignments} assignment slots in use${data.can_record_decisions ? " · authorised to record lending decisions" : ""}` : undefined}
        actions={<Button asChild><Link href="/manager/queue"><Inbox /> Open review queue</Link></Button>} />
      <div className="mb-6 grid gap-4 sm:grid-cols-2 xl:grid-cols-5">
        <StatCard label="My manual reviews" value={s.MANUAL_REVIEW || 0} icon={ShieldCheck} tone="warning" />
        <StatCard label="Ready for eligibility" value={s.QC_CLEARED || 0} icon={Scale} tone="info" />
        <StatCard label="Awaiting decision" value={s.ELIGIBILITY_ASSESSED || 0} icon={Gavel} />
        <StatCard label="Returned to students" value={s.INCOMPLETE || 0} icon={ClipboardList} />
        <StatCard label="Unassigned in queue" value={data?.unassigned_in_queue ?? "—"} icon={Inbox} tone={data?.unassigned_in_queue ? "danger" : "success"} />
      </div>
      <div className="mb-3 flex items-center justify-between">
        <h2 className="text-sm font-semibold uppercase tracking-wide text-muted-foreground">My assigned applications</h2>
        <Button variant="ghost" size="sm" asChild><Link href="/manager/applications">All applications <ArrowRight /></Link></Button>
      </div>
      <div className="mb-8"><ApplicationsTable fixedAssigned="me" showFilters={false} emptyText="Nothing assigned to you right now. Pick up work from the review queue." /></div>
      <h2 className="mb-3 text-sm font-semibold uppercase tracking-wide text-muted-foreground">Portfolio</h2>
      <AnalyticsDashboard compact />
    </>
  );
}
