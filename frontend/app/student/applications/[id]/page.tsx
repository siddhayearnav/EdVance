"use client";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useCallback, useState } from "react";
import { CheckCircle2, Circle, Loader2, Pencil, Undo2, XCircle } from "lucide-react";
import { toast } from "sonner";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Alert } from "@/components/ui/misc";
import { KeyValue, LoadingBlock, PageHeader } from "@/components/common";
import { AppStatusBadge, QCBadge } from "@/components/status";
import { DocumentManager } from "@/components/student/document-manager";
import { ReasonDialog } from "@/components/manager/reason-dialog";
import { useApi, usePolling } from "@/hooks/use-api";
import { api } from "@/lib/api";
import { cn, datetime, money } from "@/lib/utils";
import type { Application, QCReport } from "@/types";

// Mirrors STUDENT_WITHDRAWABLE in backend/app/applications/workflow.py
const WITHDRAWABLE = ["DRAFT", "SUBMITTED", "INCOMPLETE", "MANUAL_REVIEW", "QC_CLEARED", "ELIGIBILITY_ASSESSED"];

const JOURNEY = [
  { key: "SUBMITTED", label: "Submitted" },
  { key: "QC", label: "Document quality check" },
  { key: "REVIEW", label: "Officer review" },
  { key: "ELIGIBILITY", label: "Eligibility assessment" },
  { key: "DECISION", label: "Decision" },
];

function stageIndex(status: string): number {
  return { DRAFT: -1, SUBMITTED: 0, PROCESSING: 1, INCOMPLETE: 1, MANUAL_REVIEW: 2, QC_CLEARED: 3, ELIGIBILITY_ASSESSED: 3, SANCTIONED: 5, REJECTED: 5, WITHDRAWN: 0 }[status] ?? 0;
}

interface HistoryRow { id: string; from_status: string | null; to_status: string; reason: string | null; changed_by: string | null; created_at: string }
interface Decision { decision: string; sanctioned_amount: number | null; interest_rate: number | null; tenure_months: number | null; conditions: string | null; reason: string; created_at: string }

export default function ApplicationStatusPage() {
  const { id } = useParams<{ id: string }>();
  const app = useApi<Application>(`/applications/${id}`);
  const history = useApi<HistoryRow[]>(`/applications/${id}/history`);
  const report = useApi<QCReport>(app.data && !["DRAFT", "SUBMITTED"].includes(app.data.status) ? `/applications/${id}/qc/report` : null, [app.data?.status]);
  const decision = useApi<Decision | null>(app.data && ["SANCTIONED", "REJECTED"].includes(app.data.status) ? `/applications/${id}/decision` : null, [app.data?.status]);
  const processing = !!app.data && ["SUBMITTED", "PROCESSING"].includes(app.data.status);
  const poll = useCallback(() => { app.reload(); history.reload(); }, [app, history]);
  usePolling(processing, poll);
  const [withdrawOpen, setWithdrawOpen] = useState(false);

  if (app.loading && !app.data) return <LoadingBlock rows={8} />;
  if (!app.data) return <Alert variant="danger">{app.error || "Application not found"}</Alert>;
  const a = app.data;
  const idx = stageIndex(a.status);
  const incomplete = a.status === "INCOMPLETE";

  return (
    <>
      <PageHeader title={`Application ${a.reference_no}`} description={<span className="inline-flex flex-wrap items-center gap-2"><AppStatusBadge status={a.status} /> {a.course_name} · {a.institution_name}</span>}
        actions={
          <div className="flex flex-wrap gap-2">
            {(incomplete || a.status === "DRAFT") && <Button asChild><Link href={`/student/applications/${a.id}/edit`}><Pencil /> {incomplete ? "Fix and resubmit" : "Continue editing"}</Link></Button>}
            {WITHDRAWABLE.includes(a.status) && <Button variant="outline" onClick={() => setWithdrawOpen(true)}><Undo2 /> Withdraw</Button>}
          </div>
        } />
      <ReasonDialog open={withdrawOpen} onOpenChange={setWithdrawOpen} title="Withdraw this application?" variant="destructive" confirmLabel="Withdraw application" minLength={3}
        description="Withdrawing is final. The application stops here and cannot be reopened; you can start a new one later."
        onSubmit={async (reason) => {
          await api.post(`/applications/${a.id}/withdraw`, { reason });
          toast.success("Application withdrawn");
          setWithdrawOpen(false);
          app.reload();
          history.reload();
        }} />

      <Card className="mb-6 p-5">
        <ol className="grid gap-4 sm:grid-cols-5">
          {JOURNEY.map((j, i) => {
            const done = i < idx || (i === 4 && idx === 5);
            const current = i === idx && idx < 5;
            const failed = (incomplete && i === 1) || (a.status === "REJECTED" && i === 4);
            return (
              <li key={j.key} className="flex items-center gap-2.5 sm:flex-col sm:items-start">
                {failed ? <XCircle className="size-5 text-amber-600" /> : done ? <CheckCircle2 className="size-5 text-emerald-600" /> : current ? (processing && i === 1 ? <Loader2 className="size-5 animate-spin text-primary" /> : <Circle className="size-5 fill-primary/15 text-primary" />) : <Circle className="size-5 text-muted-foreground/50" />}
                <span className={cn("text-sm", current || done ? "font-medium" : "text-muted-foreground")}>{j.label}</span>
              </li>
            );
          })}
        </ol>
      </Card>

      {processing && <Alert variant="info" title="Checking your documents" className="mb-6">EDVANCE is reading and verifying your documents. This page updates automatically.</Alert>}
      {decision.data && (
        <Alert variant={decision.data.decision === "SANCTIONED" ? "success" : "danger"} title={decision.data.decision === "SANCTIONED" ? "Your loan has been sanctioned" : "Your application was not approved"} className="mb-6">
          {decision.data.decision === "SANCTIONED" ? (
            <>Amount {money(decision.data.sanctioned_amount)} at {decision.data.interest_rate}% for {decision.data.tenure_months} months. {decision.data.conditions && <>Conditions: {decision.data.conditions}</>}</>
          ) : <>Reason: {decision.data.reason}</>}
        </Alert>
      )}

      <div className="grid gap-6 lg:grid-cols-[1.4fr_1fr]">
        <div className="space-y-6">
          {report.data && (
            <Card>
              <CardHeader className="flex-row items-start justify-between gap-3">
                <div><CardTitle>Document quality check</CardTitle><CardDescription>Run {report.data.run_number} · {datetime(report.data.completed_at || report.data.queued_at)}</CardDescription></div>
                <QCBadge status={report.data.status} />
              </CardHeader>
              <CardContent className="space-y-4">
                {report.data.status === "PASS" && <p className="text-sm text-muted-foreground">All required documents were received and are consistent with your application. {report.data.summary.disclaimer}</p>}
                {report.data.status === "REVIEW" && <p className="text-sm text-muted-foreground">A loan officer is verifying some details. You will be notified if anything is needed from you.</p>}
                {!!report.data.summary.documents_missing?.length && (
                  <div><p className="mb-1 text-sm font-medium">Missing documents</p><ul className="list-inside list-disc text-sm text-amber-800">{report.data.summary.documents_missing.map((m) => <li key={m}>{m}</li>)}</ul></div>
                )}
                {incomplete && !!report.data.results.length && (
                  <div>
                    <p className="mb-2 text-sm font-medium">Issues to fix</p>
                    <ul className="space-y-2">
                      {report.data.results.map((r) => (
                        <li key={r.id} className="rounded-md border bg-amber-50/50 p-3 text-sm">
                          <p className="font-medium">{r.title}</p>
                          {r.explanation && <p className="text-muted-foreground">{r.explanation}</p>}
                          {r.suggested_action && <p className="mt-1 text-xs">Suggested: {r.suggested_action}</p>}
                        </li>
                      ))}
                    </ul>
                  </div>
                )}
              </CardContent>
            </Card>
          )}
          <DocumentManager applicationId={a.id} loanProductId={a.loan_product_id} documents={a.documents} editable={incomplete} onChange={app.reload} />
        </div>
        <div className="space-y-6">
          <Card>
            <CardHeader><CardTitle>Summary</CardTitle></CardHeader>
            <CardContent>
              <KeyValue cols={1} items={[["Loan product", a.loan_product?.name], ["Requested amount", money(a.requested_amount)], ["Submitted", datetime(a.submitted_at)], ["Submissions", String(a.submission_count)], ["Assigned officer", a.assigned_manager?.name || "Not yet assigned"]]} />
            </CardContent>
          </Card>
          <Card>
            <CardHeader><CardTitle>Status history</CardTitle></CardHeader>
            <CardContent>
              <ol className="relative space-y-4 border-l pl-5">
                {history.data?.slice().reverse().map((h) => (
                  <li key={h.id} className="relative">
                    <span className="absolute -left-[25px] top-1 size-2.5 rounded-full border-2 border-card bg-primary" />
                    <div className="flex flex-wrap items-center gap-2"><AppStatusBadge status={h.to_status} /><span className="text-xs text-muted-foreground">{datetime(h.created_at)}</span></div>
                    {h.reason && <p className="mt-1 text-sm text-muted-foreground">{h.reason}</p>}
                  </li>
                ))}
              </ol>
            </CardContent>
          </Card>
        </div>
      </div>
    </>
  );
}
