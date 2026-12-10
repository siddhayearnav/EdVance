"use client";
import Link from "next/link";
import { Activity, ArrowRight, FileStack, Inbox, Timer, Users } from "lucide-react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Alert } from "@/components/ui/misc";
import { PageHeader, StatCard } from "@/components/common";
import { HealthBadge, type SystemHealth } from "@/components/admin/health";
import { AnalyticsDashboard } from "@/components/shared/analytics-dashboard";
import { useApi } from "@/hooks/use-api";
import type { ApplicationSummary, Paged } from "@/types";

export default function AdminOverview() {
  const health = useApi<SystemHealth>("/admin/system/health");
  const unassigned = useApi<Paged<ApplicationSummary>>("/applications?assigned=unassigned&page_size=1");
  const h = health.data;
  const totalUsers = h ? Object.values(h.users).reduce((a, b) => a + b, 0) : null;
  const services = h ? [["Database", h.database.status], ["Redis queue", h.redis.status], ["QC workers", h.workers.status], ["OCR engine", h.ocr.status]] : [];
  const degraded = services.filter(([, s]) => s !== "ok");
  return (
    <>
      <PageHeader title="Administration" description="System status, workload and portfolio at a glance."
        actions={<Button variant="outline" asChild><Link href="/admin/monitoring"><Activity /> System monitoring</Link></Button>} />
      {h && degraded.length > 0 && (
        <Alert variant="warning" className="mb-4" title="Some services need attention">
          {degraded.map(([n]) => n).join(", ")} {degraded.length === 1 ? "is" : "are"} not healthy. Quality checks that cannot run are reported as REVIEW, never PASS.
        </Alert>
      )}
      <div className="mb-6 grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard label="Users" value={totalUsers ?? "—"} hint={h ? `${h.users.student ?? 0} students · ${h.users.loan_manager ?? 0} managers · ${h.users.admin ?? 0} admins` : undefined} icon={Users} />
        <StatCard label="Unassigned applications" value={unassigned.data?.total ?? "—"} icon={Inbox} tone={unassigned.data?.total ? "warning" : "success"} hint="Submitted, waiting for an officer" />
        <StatCard label="QC runs (24h)" value={h?.qc_last_24h.runs ?? "—"} hint={h ? `${h.qc_last_24h.pipeline_failures} pipeline failures` : undefined} icon={Timer} tone={h?.qc_last_24h.pipeline_failures ? "danger" : "default"} />
        <StatCard label="Document versions" value={h?.documents.versions ?? "—"} hint={h ? `${h.documents.failed} failed · ${h.documents.pending} pending` : undefined} icon={FileStack} />
      </div>
      <Card className="mb-6">
        <CardHeader className="flex-row items-center justify-between space-y-0">
          <CardTitle className="text-base">Services</CardTitle>
          <Button variant="ghost" size="sm" asChild><Link href="/admin/monitoring">Details <ArrowRight /></Link></Button>
        </CardHeader>
        <CardContent className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          {health.loading && !h && <p className="text-sm text-muted-foreground">Checking services…</p>}
          {services.map(([name, status]) => (
            <div key={name} className="flex items-center justify-between rounded-md border px-3 py-2 text-sm"><span>{name}</span><HealthBadge status={status} /></div>
          ))}
        </CardContent>
      </Card>
      <h2 className="mb-3 text-sm font-semibold uppercase tracking-wide text-muted-foreground">Portfolio</h2>
      <AnalyticsDashboard compact />
    </>
  );
}
