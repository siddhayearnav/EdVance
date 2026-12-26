"use client";
import Link from "next/link";
import { ArrowRight } from "lucide-react";
import { Button } from "@/components/ui/button";
import { LoadingBlock, PageHeader } from "@/components/common";
import { ReviewLanes } from "@/components/manager/review-lanes";
import { AnalyticsDashboard } from "@/components/shared/analytics-dashboard";
import { useApi } from "@/hooks/use-api";
import { useAuth } from "@/lib/auth";
import type { ApplicationSummary, Paged } from "@/types";

interface MgrOverview { assigned_by_status: Record<string, number>; assigned_total: number; unassigned_in_queue: number; max_active_assignments: number; can_record_decisions: boolean }

export default function ManagerOverview() {
  const { user } = useAuth();
  const { data } = useApi<MgrOverview>("/managers/me/overview");
  const mine = useApi<Paged<ApplicationSummary>>("/applications?assigned=me&page_size=100");
  const waiting = data?.unassigned_in_queue;
  return (
    <>
      <PageHeader title={`Good day, ${user?.full_name.split(" ")[0]}`}
        description={data ? `${data.assigned_total} of ${data.max_active_assignments} assignment slots in use${data.can_record_decisions ? ". You can record lending decisions." : "."}` : undefined}
        actions={<Button size="lg" asChild><Link href="/manager/queue">Review queue{waiting ? ` (${waiting} waiting)` : ""}</Link></Button>} />
      {mine.data ? <ReviewLanes items={mine.data.items} counts={data?.assigned_by_status} /> : mine.error ? <p className="text-sm text-destructive">{mine.error}</p> : <LoadingBlock rows={5} />}
      <div className="mt-4 mb-10"><Button variant="ghost" className="-ml-4" asChild><Link href="/manager/applications">All applications <ArrowRight /></Link></Button></div>
      <h2 className="mb-3 text-xl font-semibold tracking-[-.015em]">Portfolio</h2>
      <AnalyticsDashboard compact />
    </>
  );
}
