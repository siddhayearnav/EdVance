"use client";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useMemo, useState } from "react";
import { ArrowLeft, Check, Download, FilePlus2, Flag, Pencil, RefreshCw, RotateCcw, ShieldCheck, Tag, XCircle } from "lucide-react";
import { toast } from "sonner";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Alert } from "@/components/ui/misc";
import { Input, NativeSelect } from "@/components/ui/input";
import { Field } from "@/components/ui/label";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { EmptyState, KeyValue, LoadingBlock, PageHeader } from "@/components/common";
import { CheckBadge, ConfidencePill, SeverityBadge } from "@/components/status";
import { ReasonDialog } from "@/components/manager/reason-dialog";
import { useApi } from "@/hooks/use-api";
import { applicationsHref, useAuth } from "@/lib/auth";
import { api } from "@/lib/api";
import { bytes, cn, datetime, titleCase } from "@/lib/utils";
import type { AppDocument, Application, ExtractedField, QCReport } from "@/types";

interface HistoryEntry {
  id: string;
  field_name: string | null;
  action: string;
  previous_value: string | null;
  corrected_value: string | null;
  reason: string | null;
  created_at: string;
  reviewer_id: string;
  reviewer: string;
}

const FIELD_STATUS: Record<string, { label: string; variant: "success" | "warning" | "danger" | "info" | "secondary" }> = {
  extracted: { label: "Extracted", variant: "secondary" },
  low_confidence: { label: "Low confidence", variant: "warning" },
  not_found: { label: "Not found", variant: "danger" },
  confirmed: { label: "Confirmed", variant: "success" },
  corrected: { label: "Corrected", variant: "info" },
};

const DOC_STATUS_VARIANT: Record<string, "success" | "warning" | "danger" | "info" | "secondary"> = {
  VERIFIED: "success", NEEDS_REVIEW: "warning", REPLACEMENT_REQUESTED: "danger", PROCESSED: "info", UPLOADED: "secondary", REJECTED: "danger",
};

type Action =
  | { kind: "confirm"; field: ExtractedField }
  | { kind: "correct"; field: ExtractedField }
  | { kind: "add" }
  | { kind: "verify" }
  | { kind: "reject" }
  | { kind: "type" }
  | { kind: "flag"; field?: ExtractedField }
  | { kind: "replace" }
  | { kind: "reprocess" };

export default function DocumentVerificationPage() {
  const { id, docId } = useParams<{ id: string; docId: string }>();
  const { user } = useAuth();
  const app = useApi<Application>(`/applications/${id}`);
  const doc = useApi<AppDocument>(`/documents/${docId}`);
  const history = useApi<HistoryEntry[]>(`/documents/${docId}/verification-history`);
  const report = useApi<QCReport>(app.data && app.data.status !== "SUBMITTED" ? `/applications/${id}/qc/report` : null, [app.data?.status]);
  const types = useApi<{ value: string; label: string }[]>("/catalog/document-types");

  const [versionNo, setVersionNo] = useState<number | null>(null);
  const [action, setAction] = useState<Action | null>(null);
  const [newValue, setNewValue] = useState("");
  const [newFieldName, setNewFieldName] = useState("");
  const [newType, setNewType] = useState("");

  const d = doc.data;
  const a = app.data;
  const canAct = !!a && a.assigned_manager?.user_id === user?.id && ["MANUAL_REVIEW", "QC_CLEARED", "ELIGIBILITY_ASSESSED", "INCOMPLETE"].includes(a.status);
  const shownVersion = versionNo ?? d?.current_version_no ?? 1;
  const isCurrent = !!d && shownVersion === d.current_version_no;
  const version = d?.versions?.find((v) => v.version_no === shownVersion) ?? d?.current_version ?? null;
  const cv = d?.current_version ?? null;
  const fields = cv?.extracted_fields ?? [];

  const related = useMemo(() => {
    if (!report.data) return { results: [], flags: [] };
    return {
      results: report.data.results.filter((r) => r.document_ids?.includes(docId) && r.status !== "pass"),
      flags: report.data.risk_flags.filter((f) => f.document_id === docId),
    };
  }, [report.data, docId]);

  function refresh() {
    doc.reload();
    history.reload();
    app.reload();
  }

  function open(next: Action) {
    setAction(next);
    setNewValue(next.kind === "correct" ? next.field.value ?? "" : "");
    setNewFieldName("");
    setNewType(d?.effective_type && d.effective_type !== "unknown" ? d.effective_type : d?.declared_type ?? "");
  }

  async function submit(reason: string) {
    if (!action) return;
    switch (action.kind) {
      case "confirm":
        await api.post(`/documents/${docId}/fields/${action.field.id}/confirm`, { reason });
        toast.success(`${titleCase(action.field.field_name)} confirmed`);
        break;
      case "correct":
        if (!newValue.trim()) throw new Error("Enter the corrected value");
        await api.post(`/documents/${docId}/fields/${action.field.id}/correct`, { value: newValue.trim(), reason });
        toast.success(`${titleCase(action.field.field_name)} corrected`);
        break;
      case "add":
        if (!/^[a-z_]{2,64}$/.test(newFieldName)) throw new Error("Field name must be lowercase letters and underscores, e.g. date_of_birth");
        if (!newValue.trim()) throw new Error("Enter the value");
        await api.post(`/documents/${docId}/fields`, { field_name: newFieldName, value: newValue.trim(), reason });
        toast.success("Field recorded");
        break;
      case "verify":
        await api.post(`/documents/${docId}/verify`, { action: "verify_document", reason });
        toast.success("Document marked as verified");
        break;
      case "reject":
        await api.post(`/documents/${docId}/verify`, { action: "reject_document", reason });
        toast.success("Document marked as needing review");
        break;
      case "type":
        await api.post(`/documents/${docId}/verify`, { action: "confirm_type", verified_type: newType, reason });
        toast.success("Document type recorded. Re-run QC to re-extract fields for the new type.");
        break;
      case "flag":
        await api.post(`/documents/${docId}/verify`, { action: "flag_discrepancy", field_name: action.field?.field_name ?? null, reason });
        toast.success("Discrepancy flagged");
        break;
      case "replace":
        await api.post(`/documents/${docId}/request-replacement`, { reason });
        toast.success("Replacement requested. The student has been notified.");
        break;
      case "reprocess":
        await api.post(`/documents/${docId}/reprocess`);
        toast.success("Document queued for reprocessing. A new QC run has started.");
        break;
    }
    refresh();
  }

  if ((doc.loading && !d) || (app.loading && !a)) return <LoadingBlock rows={8} />;
  if (!d || !a) return <Alert variant="danger">{doc.error || app.error || "Document not found"}</Alert>;

  const previewUrl = isCurrent ? `/api/documents/${d.id}/preview` : `/api/documents/${d.id}/versions/${shownVersion}/preview`;
  const isPdf = version?.mime_type === "application/pdf";
  const cls = cv?.classification;
  const meta = (cv?.file_metadata ?? {}) as Record<string, unknown>;

  const dialog = action && dialogCopy(action);

  return (
    <div>
      <Link href={`${applicationsHref(user?.role)}/${a.id}?tab=documents`} className="mb-3 inline-flex items-center gap-1 text-sm text-muted-foreground hover:text-foreground">
        <ArrowLeft className="size-4" /> {a.reference_no} · {a.applicant_name}
      </Link>
      <PageHeader
        title={d.effective_type_label}
        description={<span>{cv?.original_filename} · version {d.current_version_no} · uploaded {datetime(cv?.uploaded_at)}</span>}
        actions={
          canAct ? (
            <>
              <Button variant="outline" onClick={() => open({ kind: "reprocess" })}><RefreshCw /> Reprocess</Button>
              <Button variant="outline" onClick={() => open({ kind: "replace" })}><RotateCcw /> Request replacement</Button>
              <Button variant="outline" onClick={() => open({ kind: "reject" })}><XCircle /> Needs review</Button>
              <Button variant="success" onClick={() => open({ kind: "verify" })} disabled={d.status === "VERIFIED"}><ShieldCheck /> Mark verified</Button>
            </>
          ) : undefined
        }
      />

      <div className="mb-4 flex flex-wrap items-center gap-2 text-sm">
        <Badge variant={DOC_STATUS_VARIANT[d.status] ?? "secondary"}>{titleCase(d.status)}</Badge>
        <span className="text-muted-foreground">Declared as</span> <Badge variant="outline">{d.declared_type_label}</Badge>
        {d.detected_type && <><span className="text-muted-foreground">detected as</span> <Badge variant="outline">{titleCase(d.detected_type)}</Badge> <ConfidencePill value={d.classification_confidence} /></>}
        {d.verified_type && <><span className="text-muted-foreground">verified as</span> <Badge variant="success">{titleCase(d.verified_type)}</Badge></>}
        {cv?.ocr_confidence != null && <><span className="text-muted-foreground">OCR</span> <ConfidencePill value={cv.ocr_confidence} /></>}
      </div>

      {d.type_mismatch && (
        <Alert variant="warning" className="mb-4" title="Declared type differs from detected type">
          The student uploaded this as {d.declared_type_label}, but the classifier detected {titleCase(d.detected_type || "unknown")}. Confirm the correct type before relying on extracted values.
          {canAct && <Button size="sm" variant="outline" className="ml-3" onClick={() => open({ kind: "type" })}><Tag /> Confirm type</Button>}
        </Alert>
      )}
      {!canAct && <Alert variant="info" className="mb-4">Read-only view. Only the assigned officer can verify documents while the application is under review.</Alert>}
      {cv?.processing_error && <Alert variant="danger" className="mb-4" title="Processing error">{cv.processing_error}</Alert>}

      <div className="grid gap-4 xl:grid-cols-2">
        {/* LEFT: original document */}
        <Card className="xl:sticky xl:top-4 xl:self-start">
          <CardHeader className="flex-row items-center justify-between gap-2 space-y-0">
            <div>
              <CardTitle className="text-base">Original document</CardTitle>
              <CardDescription>{version?.original_filename} · {bytes(version?.size_bytes ?? 0)} · {version?.page_count ?? 1} page(s)</CardDescription>
            </div>
            <div className="flex items-center gap-2">
              {(d.versions?.length ?? 0) > 1 && (
                <NativeSelect value={shownVersion} onChange={(e) => setVersionNo(Number(e.target.value))} className="h-8 w-auto" aria-label="Version">
                  {d.versions!.map((v) => <option key={v.version_no} value={v.version_no}>v{v.version_no}{v.version_no === d.current_version_no ? " (current)" : ""}</option>)}
                </NativeSelect>
              )}
              <Button size="sm" variant="outline" asChild>
                <a href={previewUrl} target="_blank" rel="noopener noreferrer"><Download /> Open</a>
              </Button>
            </div>
          </CardHeader>
          <CardContent>
            <div className="overflow-hidden rounded-md border bg-muted/40">
              {isPdf ? (
                <iframe key={previewUrl} src={previewUrl} title="Document preview" className="h-[72vh] w-full" />
              ) : (
                // eslint-disable-next-line @next/next/no-img-element
                <img key={previewUrl} src={previewUrl} alt={`Preview of ${version?.original_filename}`} className="mx-auto max-h-[72vh] w-auto object-contain" />
              )}
            </div>
            {version?.replacement_reason && <p className="mt-2 text-xs text-muted-foreground">Replacement reason: {version.replacement_reason}</p>}
          </CardContent>
        </Card>

        {/* RIGHT: extracted information */}
        <div className="space-y-4">
          <Card>
            <CardHeader className="flex-row items-center justify-between gap-2 space-y-0">
              <div>
                <CardTitle className="text-base">Extracted information</CardTitle>
                <CardDescription>From version {d.current_version_no}. Confidence is shown beside each value; confirm or correct before relying on it.</CardDescription>
              </div>
              {canAct && <Button size="sm" variant="outline" onClick={() => open({ kind: "add" })}><FilePlus2 /> Add field</Button>}
            </CardHeader>
            <CardContent className="space-y-2">
              {!isCurrent && <Alert variant="info">You are previewing an older version on the left. Extracted fields always come from the current version.</Alert>}
              {fields.length === 0 && <EmptyState title="No fields extracted" description={cv?.processing_status === "pending" ? "This version has not been processed yet." : "OCR found no recognisable fields. Enter values manually or request a clearer copy."} />}
              {fields.map((f) => {
                const st = FIELD_STATUS[f.status] ?? { label: f.status, variant: "secondary" as const };
                const done = f.status === "confirmed" || f.status === "corrected";
                return (
                  <div key={f.id} className={cn("rounded-md border p-3", f.status === "low_confidence" && "border-warning/30 bg-warning-well", f.status === "not_found" && "border-danger/30 bg-danger-well")}>
                    <div className="flex flex-wrap items-start justify-between gap-2">
                      <div className="min-w-0">
                        <div className="text-xs font-medium uppercase tracking-wide text-muted-foreground">{titleCase(f.field_name)}</div>
                        <div className="mt-0.5 break-words font-medium">{f.value ?? <span className="text-muted-foreground italic">not found</span>}</div>
                        {f.normalized_value && f.normalized_value !== f.value && <div className="text-xs text-muted-foreground">Normalised: {f.normalized_value}</div>}
                        {f.original_value && f.original_value !== f.value && <div className="text-xs text-muted-foreground">OCR read: <span className="line-through">{f.original_value}</span></div>}
                        {f.evidence && <div className="mt-1 truncate text-xs text-muted-foreground" title={f.evidence}>Evidence{f.source_page ? ` (p.${f.source_page})` : ""}: “{f.evidence}”</div>}
                      </div>
                      <div className="flex shrink-0 items-center gap-2">
                        <ConfidencePill value={f.confidence} />
                        <Badge variant={st.variant}>{st.label}</Badge>
                      </div>
                    </div>
                    {canAct && (
                      <div className="mt-2 flex flex-wrap gap-2">
                        <Button size="sm" variant="outline" disabled={!f.value || f.status === "confirmed"} onClick={() => open({ kind: "confirm", field: f })}><Check /> Confirm</Button>
                        <Button size="sm" variant="outline" onClick={() => open({ kind: "correct", field: f })}><Pencil /> {done ? "Edit" : "Correct"}</Button>
                        <Button size="sm" variant="ghost" onClick={() => open({ kind: "flag", field: f })}><Flag /> Flag</Button>
                      </div>
                    )}
                  </div>
                );
              })}
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle className="text-base">QC findings for this document</CardTitle>
              <CardDescription>Discrepancies and risk indicators from the latest quality check. Resolve them on the application&apos;s QC tab.</CardDescription>
            </CardHeader>
            <CardContent className="space-y-2">
              {related.results.length === 0 && related.flags.length === 0 && <p className="text-sm text-muted-foreground">No open findings reference this document.</p>}
              {related.results.map((r) => (
                <div key={r.id} className="rounded-md border p-3 text-sm">
                  <div className="flex flex-wrap items-center gap-2"><CheckBadge status={r.status} /><SeverityBadge severity={r.severity} /><span className="font-medium">{r.title}</span>{r.resolution && <Badge variant="success">{titleCase(r.resolution)}</Badge>}</div>
                  {(r.value_a || r.value_b) && (
                    <div className="mt-1 grid gap-1 text-xs sm:grid-cols-2">
                      <div><span className="text-muted-foreground">{r.source_a}:</span> {r.value_a ?? "—"}</div>
                      <div><span className="text-muted-foreground">{r.source_b}:</span> {r.value_b ?? "—"}</div>
                    </div>
                  )}
                  {r.explanation && <p className="mt-1 text-xs text-muted-foreground">{r.explanation}</p>}
                </div>
              ))}
              {related.flags.map((f) => (
                <div key={f.id} className="rounded-md border border-warning/30 bg-warning-well p-3 text-sm">
                  <div className="flex flex-wrap items-center gap-2"><SeverityBadge severity={f.severity} /><span className="font-medium">{titleCase(f.flag_type)}</span><Badge variant="outline">{titleCase(f.status)}</Badge></div>
                  <p className="mt-1 text-xs text-muted-foreground">{f.description}</p>
                </div>
              ))}
              <Link href={`${applicationsHref(user?.role)}/${a.id}?tab=qc`} className="inline-block text-sm text-primary hover:underline">Open full QC report</Link>
            </CardContent>
          </Card>

          <Tabs defaultValue="history">
            <TabsList>
              <TabsTrigger value="history">Verification history</TabsTrigger>
              <TabsTrigger value="classification">Classification</TabsTrigger>
              <TabsTrigger value="ocr">OCR text</TabsTrigger>
              <TabsTrigger value="metadata">File metadata</TabsTrigger>
            </TabsList>
            <TabsContent value="history">
              <Card><CardContent className="pt-4">
                {(history.data ?? []).length === 0 ? <p className="text-sm text-muted-foreground">No manual verification actions yet.</p> : (
                  <ol className="space-y-3">
                    {history.data!.map((h) => (
                      <li key={h.id} className="border-l-2 border-primary/30 pl-3 text-sm">
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="font-medium">{titleCase(h.action)}</span>
                          {h.field_name && <Badge variant="outline">{titleCase(h.field_name)}</Badge>}
                          <span className="text-xs text-muted-foreground">{h.reviewer} · {datetime(h.created_at)}</span>
                        </div>
                        {h.action === "correct_field" && <div className="text-xs"><span className="text-muted-foreground">Previous:</span> {h.previous_value ?? "—"} <span className="text-muted-foreground">→ Corrected:</span> {h.corrected_value}</div>}
                        {h.reason && <div className="text-xs text-muted-foreground">Reason: {h.reason}</div>}
                        <div className="text-[11px] text-muted-foreground">Reviewer ID {h.reviewer_id}</div>
                      </li>
                    ))}
                  </ol>
                )}
              </CardContent></Card>
            </TabsContent>
            <TabsContent value="classification">
              <Card><CardContent className="space-y-3 pt-4 text-sm">
                {!cls ? <p className="text-muted-foreground">Not classified yet.</p> : (
                  <>
                    <KeyValue items={[["Detected type", titleCase(cls.doc_type)], ["Confidence", <ConfidencePill key="c" value={cls.confidence} />], ["Above threshold", cls.confident ? "Yes" : "No"]]} />
                    <div>
                      <div className="mb-1 text-xs font-medium uppercase text-muted-foreground">Evidence</div>
                      <ul className="list-disc pl-5 text-xs">{cls.evidence.map((e, i) => <li key={i}>{e}</li>)}</ul>
                    </div>
                    <div>
                      <div className="mb-1 text-xs font-medium uppercase text-muted-foreground">Scores by type</div>
                      <div className="flex flex-wrap gap-1">
                        {Object.entries(cls.scores).sort((x, y) => y[1] - x[1]).slice(0, 6).map(([k, v]) => <Badge key={k} variant="outline">{titleCase(k)} {v.toFixed(1)}</Badge>)}
                      </div>
                    </div>
                    {canAct && <Button size="sm" variant="outline" onClick={() => open({ kind: "type" })}><Tag /> Set verified type</Button>}
                  </>
                )}
              </CardContent></Card>
            </TabsContent>
            <TabsContent value="ocr">
              <Card><CardContent className="space-y-3 pt-4">
                {(cv?.ocr_pages ?? []).length === 0 ? <p className="text-sm text-muted-foreground">No OCR text stored.</p> : cv!.ocr_pages!.map((p) => (
                  <div key={p.page}>
                    <div className="mb-1 flex items-center gap-2 text-xs text-muted-foreground">Page {p.page} · {p.method === "text_layer" ? "PDF text layer" : "OCR"} · {p.word_count} words <ConfidencePill value={p.confidence} /></div>
                    <pre className="max-h-72 overflow-auto whitespace-pre-wrap rounded-md bg-muted p-3 text-xs">{p.text}</pre>
                  </div>
                ))}
              </CardContent></Card>
            </TabsContent>
            <TabsContent value="metadata">
              <Card><CardContent className="pt-4 text-sm">
                <KeyValue items={[
                  ["MIME type", cv?.mime_type ?? "—"],
                  ["SHA-256", <code key="s" className="break-all text-xs">{cv?.sha256}</code>],
                  ["OCR engine", cv?.ocr_engine ?? "—"],
                  ["Processed", datetime(cv?.processed_at)],
                  ...Object.entries(meta).filter(([, v]) => v !== null && v !== "" && typeof v !== "object").map(([k, v]) => [titleCase(k), String(v)] as [string, React.ReactNode]),
                ]} />
              </CardContent></Card>
            </TabsContent>
          </Tabs>
        </div>
      </div>

      {action && dialog && (
        <ReasonDialog
          open
          onOpenChange={(o) => !o && setAction(null)}
          title={dialog.title}
          description={dialog.description}
          confirmLabel={dialog.confirm}
          variant={dialog.variant}
          minLength={3}
          onSubmit={submit}
        >
          {(action.kind === "correct" || action.kind === "add") && (
            <div className="space-y-3">
              {action.kind === "add" && (
                <Field label="Field name" hint="Lowercase with underscores, e.g. date_of_birth" required>
                  <Input value={newFieldName} onChange={(e) => setNewFieldName(e.target.value.toLowerCase())} placeholder="date_of_birth" />
                </Field>
              )}
              {action.kind === "correct" && <p className="text-sm"><span className="text-muted-foreground">Current value:</span> {action.field.value ?? "not found"}</p>}
              <Field label={action.kind === "correct" ? "Corrected value" : "Value"} required>
                <Input value={newValue} onChange={(e) => setNewValue(e.target.value)} />
              </Field>
            </div>
          )}
          {action.kind === "type" && (
            <Field label="Verified document type" required>
              <NativeSelect value={newType} onChange={(e) => setNewType(e.target.value)}>
                {(types.data ?? []).map((t) => <option key={t.value} value={t.value}>{t.label}</option>)}
              </NativeSelect>
            </Field>
          )}
        </ReasonDialog>
      )}
    </div>
  );
}

function dialogCopy(action: Action): { title: string; description: React.ReactNode; confirm: string; variant: "default" | "destructive" | "success" } {
  switch (action.kind) {
    case "confirm":
      return { title: `Confirm ${titleCase(action.field.field_name)}`, description: <>You confirm that <strong>{action.field.value}</strong> matches the original document.</>, confirm: "Confirm value", variant: "success" };
    case "correct":
      return { title: `Correct ${titleCase(action.field.field_name)}`, description: "The previous value, corrected value, your reviewer ID and the time are recorded.", confirm: "Save correction", variant: "default" };
    case "add":
      return { title: "Add a missing field", description: "Enter a value the OCR could not find. It is recorded as a manual correction.", confirm: "Save field", variant: "default" };
    case "verify":
      return { title: "Mark document as verified", description: "Records that you checked this document against the original. This is not a loan decision.", confirm: "Mark verified", variant: "success" };
    case "reject":
      return { title: "Mark document as needing review", description: "Use this when the document cannot be accepted as it stands.", confirm: "Mark needs review", variant: "destructive" };
    case "type":
      return { title: "Confirm document type", description: "Sets the type used for checklist matching and extraction. Re-run QC afterwards to re-extract fields.", confirm: "Save type", variant: "default" };
    case "flag":
      return { title: action.field ? `Flag discrepancy in ${titleCase(action.field.field_name)}` : "Flag discrepancy", description: "Describe what does not match. The flag is added to the verification history.", confirm: "Flag", variant: "destructive" };
    case "replace":
      return { title: "Request a replacement document", description: "The application moves to Incomplete and the student is notified with your reason.", confirm: "Request replacement", variant: "destructive" };
    case "reprocess":
      return { title: "Reprocess this document", description: "Runs OCR and extraction again and starts a new QC run for the application.", confirm: "Reprocess", variant: "default" };
  }
}
