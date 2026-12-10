"use client";
import { RefreshCw } from "lucide-react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Alert } from "@/components/ui/misc";
import { KeyValue, LoadingBlock, PageHeader } from "@/components/common";
import { HealthBadge, type SystemHealth } from "@/components/admin/health";
import { useApi, usePolling } from "@/hooks/use-api";
import { bytes, datetime, titleCase } from "@/lib/utils";

export default function MonitoringPage() {
  const { data: h, loading, error, reload } = useApi<SystemHealth>("/admin/system/health");
  usePolling(true, reload, 15000);
  return (
    <>
      <PageHeader title="System monitoring" description={h ? `Last checked ${datetime(h.checked_at)} · refreshes every 15 seconds` : "Live service checks"}
        actions={<Button variant="outline" onClick={reload} loading={loading}><RefreshCw /> Refresh</Button>} />
      {error && <Alert variant="danger" className="mb-4">{error}</Alert>}
      {!h ? <LoadingBlock rows={6} /> : (
        <div className="grid gap-4 lg:grid-cols-2">
          <ServiceCard title="Database (PostgreSQL)" status={h.database.status} items={[["Size", h.database.size ?? "—"], ["Error", h.database.error ?? "None"]]} />
          <ServiceCard title="Queue (Redis)" status={h.redis.status} items={[["Jobs waiting in qc queue", h.redis.queue_length ?? "—"], ["Error", h.redis.error ?? "None"]]} />
          <ServiceCard title="QC workers (Celery)" status={h.workers.status} items={[
            ["Execution mode", h.qc_execution_mode === "inline" ? "Inline (in API process)" : "Celery workers"],
            ["Workers responding", h.workers.count ?? 0],
            ["Worker names", h.workers.names?.join(", ") || "—"],
            ["Error", h.workers.error ?? "None"],
          ]} />
          <ServiceCard title="OCR engine" status={h.ocr.status} items={[["Configured engine", h.ocr.engine], ["Tesseract", h.ocr.tesseract ?? "—"], ["Error", h.ocr.error ?? "None"]]} />
          <Card>
            <CardHeader><CardTitle className="text-base">Quality checks, last 24 hours</CardTitle></CardHeader>
            <CardContent>
              <KeyValue items={[
                ["Runs queued", h.qc_last_24h.runs], ["Completed", h.qc_last_24h.completed], ["In progress", h.qc_last_24h.in_progress],
                ["Pipeline failures (forced REVIEW)", h.qc_last_24h.pipeline_failures],
                ["Average duration", h.qc_last_24h.avg_seconds != null ? `${h.qc_last_24h.avg_seconds}s` : "—"],
                ["Longest run", h.qc_last_24h.max_seconds != null ? `${h.qc_last_24h.max_seconds}s` : "—"],
              ]} />
            </CardContent>
          </Card>
          <Card>
            <CardHeader><CardTitle className="text-base">Storage and sessions</CardTitle></CardHeader>
            <CardContent>
              <KeyValue items={[
                ["Document versions", h.documents.versions], ["Processing failed", h.documents.failed], ["Pending / processing", h.documents.pending],
                ["Stored (private storage)", bytes(h.documents.stored_bytes)], ["Active sessions", h.active_sessions], ["Environment", titleCase(h.environment)],
                ...Object.entries(h.users).map(([r, n]) => [`${titleCase(r)} accounts`, n] as [string, React.ReactNode]),
              ]} />
            </CardContent>
          </Card>
        </div>
      )}
    </>
  );
}

function ServiceCard({ title, status, items }: { title: string; status: string; items: [string, React.ReactNode][] }) {
  return (
    <Card>
      <CardHeader className="flex-row items-center justify-between space-y-0"><CardTitle className="text-base">{title}</CardTitle><HealthBadge status={status} /></CardHeader>
      <CardContent><KeyValue items={items} /></CardContent>
    </Card>
  );
}
