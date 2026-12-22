"use client";
import Link from "next/link";
import { useState } from "react";
import { AlertTriangle, ArrowRightLeft, CheckCircle2, FileWarning, RefreshCw, ShieldAlert, ShieldCheck, XCircle } from "lucide-react";
import { toast } from "sonner";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Alert } from "@/components/ui/misc";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { EmptyState, KeyValue } from "@/components/common";
import { CheckBadge, ConfidencePill, QCBadge, SeverityBadge } from "@/components/status";
import { ReasonDialog } from "@/components/manager/reason-dialog";
import { api } from "@/lib/api";
import { applicationsHref, useAuth } from "@/lib/auth";
import { cn, datetime, titleCase } from "@/lib/utils";
import type { Application, QCReport, RiskFlag, ValidationResult } from "@/types";

const CATEGORY_LABEL: Record<string, string> = {
  cross_validation: "Cross-document validation", completeness: "Completeness", classification: "Classification", extraction: "Extraction", anomaly: "Anomaly", pipeline: "Pipeline", ingestion: "Ingestion",
};

export function QCReportPanel({ app, report, canAct, onChange }: { app: Application; report: QCReport | null; canAct: boolean; onChange: () => void }) {
  const { user } = useAuth();
  const documentsHref = `${applicationsHref(user?.role)}/${app.id}/documents`;
  const [resolving, setResolving] = useState<{ item: ValidationResult; resolution: "confirmed" | "overridden" } | null>(null);
  const [flagging, setFlagging] = useState<{ flag: RiskFlag; status: "dismissed" | "confirmed" } | null>(null);
  const [completeOpen, setCompleteOpen] = useState(false);
  const [rerunBusy, setRerunBusy] = useState(false);

  if (!report) return <Card><EmptyState title="No quality check yet" description="The QC report appears once the application is submitted." /></Card>;
  const inReview = app.status === "MANUAL_REVIEW";
  const docName = (id: string) => app.documents.find((d) => d.id === id)?.current_version?.original_filename || "document";
  const discrepancies = report.results.filter((r) => r.category === "cross_validation" && r.status !== "pass");
  const otherIssues = report.results.filter((r) => r.category !== "cross_validation" && r.status !== "pass");
  const passed = report.results.filter((r) => r.status === "pass");
  const openItems = report.results.filter((r) => r.requires_manual_review && !r.resolution).length + report.risk_flags.filter((f) => f.status === "open").length;
  const counts = report.summary.counts || {};

  async function rerun() {
    setRerunBusy(true);
    try {
      await api.post(`/applications/${app.id}/qc/start`);
      toast.success("Quality check re-run started");
      onChange();
    } catch (e) {
      toast.error((e as Error).message);
    } finally {
      setRerunBusy(false);
    }
  }

  const ResolveButtons = ({ item }: { item: ValidationResult }) =>
    item.resolution ? (
      <div className="text-xs">
        <Badge variant={item.resolution === "overridden" ? "neutral" : "warning"}>{item.resolution === "overridden" ? "Overridden" : "Confirmed valid"}</Badge>
        <p className="mt-1 max-w-[220px] text-muted-foreground">{item.resolution_reason} · {item.resolved_by}</p>
      </div>
    ) : item.requires_manual_review && canAct && inReview ? (
      <div className="flex flex-wrap gap-1">
        <Button size="sm" variant="outline" onClick={() => setResolving({ item, resolution: "confirmed" })} title="The finding is correct">Confirm</Button>
        <Button size="sm" variant="outline" onClick={() => setResolving({ item, resolution: "overridden" })} title="The finding is not a real problem">Override</Button>
      </div>
    ) : item.requires_manual_review ? <Badge variant="purple">Needs review</Badge> : null;

  return (
    <div className="space-y-6">
      <Card>
        <CardHeader className="flex-row flex-wrap items-start justify-between gap-3">
          <div>
            <CardTitle className="flex items-center gap-2">Quality-check report <QCBadge status={report.status} /></CardTitle>
            <CardDescription>Run {report.run_number} · {titleCase(report.trigger_reason)} · completed {datetime(report.completed_at)} {report.processing_seconds !== null && `· ${report.processing_seconds.toFixed(1)}s`}</CardDescription>
          </div>
          {canAct && ["MANUAL_REVIEW", "QC_CLEARED", "ELIGIBILITY_ASSESSED"].includes(app.status) && (
            <div className="flex flex-wrap gap-2">
              <Button variant="outline" onClick={rerun} loading={rerunBusy}><RefreshCw /> Re-run QC</Button>
              {inReview && <Button variant="success" onClick={() => setCompleteOpen(true)} disabled={openItems > 0 || !report.pipeline_complete} title={openItems ? "Resolve all open items first" : undefined}><ShieldCheck /> Complete review</Button>}
            </div>
          )}
        </CardHeader>
        <CardContent className="space-y-4">
          {!report.pipeline_complete && report.status !== "PROCESSING" && (
            <Alert variant="danger" title="Automated processing did not complete">This report cannot PASS. {report.error ? report.error.split("\n")[0] : "Reprocess failed documents or verify them manually, then re-run QC."}</Alert>
          )}
          {report.status_reasons.length > 0 && (
            <div>
              <p className="mb-1.5 text-sm font-medium">Why this result</p>
              <ul className="space-y-1 text-sm text-muted-foreground">{report.status_reasons.slice(0, 12).map((r, i) => <li key={i} className="flex gap-2"><span className="mt-2 size-1 shrink-0 rounded-full bg-muted-foreground" />{r}</li>)}</ul>
            </div>
          )}
          <div className="grid gap-3 sm:grid-cols-4 lg:grid-cols-7">
            {[["Checks", counts.checks_total], ["Passed", counts.passed], ["Failed", counts.failed], ["Warnings", counts.warnings], ["Unresolved", counts.unresolved], ["Discrepancies", counts.discrepancies], ["Anomaly flags", counts.anomaly_flags]].map(([k, v]) => (
              <div key={k as string} className="rounded-lg border bg-muted/40 px-3 py-2"><p className="text-xs text-muted-foreground">{k}</p><p className="text-lg font-semibold tabular">{v ?? 0}</p></div>
            ))}
          </div>
          <KeyValue cols={3} items={[
            ["Overall confidence", <ConfidencePill key="c" value={report.overall_confidence} />],
            ["Pipeline stages", <span key="s" className="flex flex-wrap gap-1">{Object.entries(report.stage_status).map(([k, v]) => <Badge key={k} variant={v === "ok" ? "success" : "danger"}>{titleCase(k)}</Badge>)}</span>],
            ["Open review items", <span key="o" className={cn("font-semibold", openItems ? "text-warning" : "text-success")}>{openItems}</span>],
          ]} />
          {report.resolved_at && <Alert variant="success" title="Manual review completed">{report.resolution_note} · {report.resolved_by} · {datetime(report.resolved_at)}</Alert>}
          <p className="text-xs text-muted-foreground">{report.summary.disclaimer}</p>
        </CardContent>
      </Card>

      <div className="grid gap-6 xl:grid-cols-2">
        <Card>
          <CardHeader><CardTitle>Documents received</CardTitle></CardHeader>
          <CardContent className="p-0">
            <Table>
              <TableHeader><TableRow><TableHead>Document</TableHead><TableHead>Identified as</TableHead><TableHead>Confidence</TableHead></TableRow></TableHeader>
              <TableBody>
                {(report.summary.documents_received || []).map((d) => (
                  <TableRow key={d.document_id}>
                    <TableCell><Link className="hover:underline" href={`${documentsHref}/${d.document_id}`}>{d.label}</Link></TableCell>
                    <TableCell>{d.processing_ok ? <span className="flex items-center gap-1.5">{titleCase(d.type)}{d.type !== d.declared_type && <span title={`Uploaded as ${d.declared_type}`}><ArrowRightLeft className="size-3.5 text-warning" /></span>}</span> : <Badge variant="danger">Processing failed</Badge>}</TableCell>
                    <TableCell><ConfidencePill value={d.confidence} /></TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </CardContent>
        </Card>
        <Card>
          <CardHeader><CardTitle>Document checklist</CardTitle><CardDescription>{report.summary.documents_missing?.length ? `Missing: ${report.summary.documents_missing.join(", ")}` : "All applicable mandatory documents identified"}</CardDescription></CardHeader>
          <CardContent>
            <ul className="space-y-2 text-sm">
              {(report.summary.checklist || []).map((c) => (
                <li key={c.code} className="flex items-start gap-2">
                  {!c.applies ? <span className="mt-0.5 size-4 shrink-0 rounded-full border border-dashed" /> : c.satisfied ? <CheckCircle2 className="mt-0.5 size-4 shrink-0 text-success" /> : c.level === "optional" ? <span className="mt-0.5 size-4 shrink-0 rounded-full border" /> : <XCircle className="mt-0.5 size-4 shrink-0 text-danger" />}
                  <span className={cn(!c.applies && "text-muted-foreground")}>{c.name} <span className="text-xs text-muted-foreground">({c.applies ? c.level : "not applicable"}{c.issues.length ? ` · ${c.issues.join(", ")}` : ""})</span></span>
                </li>
              ))}
            </ul>
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardHeader><CardTitle className="flex items-center gap-2"><ArrowRightLeft className="size-4" /> Discrepancies ({discrepancies.length})</CardTitle><CardDescription>Conflicting values between the application form and documents. Original values are never overwritten.</CardDescription></CardHeader>
        <CardContent className="p-0">
          {!discrepancies.length ? <EmptyState icon={CheckCircle2} title="No discrepancies found" /> : (
            <Table>
              <TableHeader><TableRow><TableHead>Check</TableHead><TableHead>Source A</TableHead><TableHead>Source B</TableHead><TableHead>Severity</TableHead><TableHead>Explanation & action</TableHead><TableHead>Resolution</TableHead></TableRow></TableHeader>
              <TableBody>
                {discrepancies.map((r) => (
                  <TableRow key={r.id} className="align-top">
                    <TableCell className="min-w-[160px]"><p className="font-medium">{r.title}</p><p className="text-xs text-muted-foreground">{titleCase(r.field_name)}</p>{r.similarity !== null && <p className="text-xs text-muted-foreground">Similarity {(r.similarity * 100).toFixed(0)}%</p>}</TableCell>
                    <TableCell className="min-w-[150px]"><p className="font-mono text-sm">{r.value_a ?? "—"}</p><p className="text-xs text-muted-foreground">{r.source_a}</p></TableCell>
                    <TableCell className="min-w-[150px]"><p className="font-mono text-sm">{r.value_b ?? "—"}</p><p className="text-xs text-muted-foreground">{r.source_b}</p></TableCell>
                    <TableCell><SeverityBadge severity={r.severity} /></TableCell>
                    <TableCell className="min-w-[240px] text-sm"><p>{r.explanation}</p>{r.suggested_action && <p className="mt-1 text-xs text-muted-foreground">→ {r.suggested_action}</p>}</TableCell>
                    <TableCell><ResolveButtons item={r} /></TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          )}
        </CardContent>
      </Card>

      <Card>
        <CardHeader><CardTitle className="flex items-center gap-2"><FileWarning className="size-4" /> Other findings ({otherIssues.length})</CardTitle><CardDescription>Completeness, classification, extraction and pipeline checks</CardDescription></CardHeader>
        <CardContent className="p-0">
          {!otherIssues.length ? <EmptyState icon={CheckCircle2} title="No other findings" /> : (
            <Table>
              <TableHeader><TableRow><TableHead>Finding</TableHead><TableHead>Category</TableHead><TableHead>Status</TableHead><TableHead>Severity</TableHead><TableHead>Details</TableHead><TableHead>Resolution</TableHead></TableRow></TableHeader>
              <TableBody>
                {otherIssues.map((r) => (
                  <TableRow key={r.id} className="align-top">
                    <TableCell className="min-w-[200px] font-medium">{r.title}</TableCell>
                    <TableCell className="text-sm">{CATEGORY_LABEL[r.category] || r.category}</TableCell>
                    <TableCell><CheckBadge status={r.status} /></TableCell>
                    <TableCell><SeverityBadge severity={r.severity} /></TableCell>
                    <TableCell className="min-w-[240px] text-sm"><p>{r.explanation}</p>{r.suggested_action && <p className="mt-1 text-xs text-muted-foreground">→ {r.suggested_action}</p>}{r.document_ids.length > 0 && <p className="mt-1 text-xs">{r.document_ids.map((id) => <Link key={id} className="mr-2 text-primary hover:underline" href={`${documentsHref}/${id}`}>{docName(id)}</Link>)}</p>}</TableCell>
                    <TableCell><ResolveButtons item={r} /></TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          )}
        </CardContent>
      </Card>

      <Card>
        <CardHeader><CardTitle className="flex items-center gap-2"><ShieldAlert className="size-4" /> Anomaly indicators ({report.risk_flags.length})</CardTitle><CardDescription>Indicators for human verification. They are not evidence of fraud.</CardDescription></CardHeader>
        <CardContent>
          {!report.risk_flags.length ? <p className="text-sm text-muted-foreground">No anomaly indicators.</p> : (
            <ul className="space-y-3">
              {report.risk_flags.map((f) => (
                <li key={f.id} className="flex flex-col gap-2 rounded-lg border p-3 sm:flex-row sm:items-start sm:justify-between">
                  <div className="flex gap-2.5">
                    <AlertTriangle className="mt-0.5 size-4 shrink-0 text-warning" />
                    <div>
                      <p className="flex flex-wrap items-center gap-2 text-sm font-medium">{titleCase(f.flag_type)} <SeverityBadge severity={f.severity} /> {f.document_id && <Link className="text-xs font-normal text-primary hover:underline" href={`${documentsHref}/${f.document_id}`}>{docName(f.document_id)}</Link>}</p>
                      <p className="text-sm text-muted-foreground">{f.description}</p>
                      {f.status !== "open" && <p className="mt-1 text-xs">{f.status === "dismissed" ? "Dismissed" : "Confirmed"}: {f.review_reason} · {f.reviewed_by}</p>}
                    </div>
                  </div>
                  {f.status === "open" && canAct && inReview && (
                    <div className="flex shrink-0 gap-1">
                      <Button size="sm" variant="outline" onClick={() => setFlagging({ flag: f, status: "dismissed" })}>Dismiss</Button>
                      <Button size="sm" variant="outline" onClick={() => setFlagging({ flag: f, status: "confirmed" })}>Confirm concern</Button>
                    </div>
                  )}
                </li>
              ))}
            </ul>
          )}
        </CardContent>
      </Card>

      <details className="rounded-xl border bg-card p-5">
        <summary className="cursor-pointer text-sm font-medium">Passed checks ({passed.length})</summary>
        <ul className="mt-3 grid gap-1.5 text-sm sm:grid-cols-2">{passed.map((p) => <li key={p.id} className="flex items-center gap-2"><CheckCircle2 className="size-3.5 text-success" />{p.title}{p.source_b && <span className="text-xs text-muted-foreground">({p.source_b})</span>}</li>)}</ul>
      </details>

      <ReasonDialog open={!!resolving} onOpenChange={(o) => !o && setResolving(null)}
        title={resolving?.resolution === "confirmed" ? "Confirm finding is valid" : "Override finding"}
        description={resolving && <><p className="font-medium text-foreground">{resolving.item.title}</p><p>{resolving.resolution === "confirmed" ? "You confirm the problem is real. High-severity confirmed findings require requesting corrected documents." : "You confirm this is not a real problem (e.g. OCR error or acceptable variation)."}</p></>}
        confirmLabel={resolving?.resolution === "confirmed" ? "Confirm finding" : "Override finding"}
        onSubmit={async (reason) => {
          await api.post(`/qc/results/${resolving!.item.id}/resolve`, { resolution: resolving!.resolution, reason });
          toast.success("Finding resolved");
          onChange();
        }} />
      <ReasonDialog open={!!flagging} onOpenChange={(o) => !o && setFlagging(null)}
        title={flagging?.status === "dismissed" ? "Dismiss anomaly indicator" : "Confirm concern"}
        description={flagging?.flag.description} confirmLabel={flagging?.status === "dismissed" ? "Dismiss" : "Confirm concern"}
        onSubmit={async (reason) => {
          await api.post(`/qc/flags/${flagging!.flag.id}/review`, { status: flagging!.status, reason });
          toast.success("Indicator reviewed");
          onChange();
        }} />
      <ReasonDialog open={completeOpen} onOpenChange={setCompleteOpen} title="Complete manual review" variant="success" confirmLabel="Clear for eligibility"
        description="All review items are resolved. The application moves to eligibility assessment. This is not a loan approval."
        onSubmit={async (reason) => {
          await api.post(`/applications/${app.id}/qc/complete-review`, { reason });
          toast.success("Review completed. Application cleared for eligibility assessment.");
          onChange();
        }} />
    </div>
  );
}
