"use client";
import { useRef, useState } from "react";
import { CheckCircle2, Circle, FileUp, RefreshCw, Trash2, Eye, AlertTriangle } from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { NativeSelect, Input } from "@/components/ui/input";
import { Field } from "@/components/ui/label";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { useApi } from "@/hooks/use-api";
import { api, errorMessage } from "@/lib/api";
import { bytes, cn, date } from "@/lib/utils";
import type { AppDocument } from "@/types";

interface Requirement { id: string; code: string; name: string; description: string | null; accepted_types: string[]; level: string; min_count: number }
const tooLarge = (file: File | null, maxMb: number | undefined) => !!file && !!maxMb && file.size > maxMb * 1024 * 1024;
const ACCEPT = ".pdf,.jpg,.jpeg,.png,application/pdf,image/jpeg,image/png";

export function DocumentManager({ applicationId, loanProductId, documents, editable, onChange }: {
  applicationId: string; loanProductId: string | null; documents: AppDocument[]; editable: boolean; onChange: () => void;
}) {
  const types = useApi<{ value: string; label: string }[]>("/catalog/document-types");
  const reqs = useApi<Requirement[]>(`/catalog/requirements${loanProductId ? `?loan_product_id=${loanProductId}` : ""}`);
  const maxMb = useApi<{ max_mb: number }>("/catalog/upload-limit").data?.max_mb;
  const [docType, setDocType] = useState("pan_card");
  const [belongsTo, setBelongsTo] = useState("student");
  const [file, setFile] = useState<File | null>(null);
  const [busy, setBusy] = useState(false);
  const [replacing, setReplacing] = useState<AppDocument | null>(null);
  const inputRef = useRef<HTMLInputElement>(null);

  async function upload() {
    if (!file) return;
    setBusy(true);
    const fd = new FormData();
    fd.append("file", file);
    fd.append("declared_type", docType);
    fd.append("belongs_to", belongsTo);
    try {
      await api.upload(`/applications/${applicationId}/documents`, fd);
      toast.success(`${file.name} uploaded`);
      setFile(null);
      if (inputRef.current) inputRef.current.value = "";
      onChange();
    } catch (e) {
      toast.error(errorMessage(e));
    } finally {
      setBusy(false);
    }
  }

  async function remove(d: AppDocument) {
    if (!window.confirm(`Remove ${d.current_version?.original_filename}?`)) return;
    try {
      await api.del(`/documents/${d.id}`);
      toast.success("Document removed");
      onChange();
    } catch (e) {
      toast.error(errorMessage(e));
    }
  }

  const uploadedTypes = new Set(documents.flatMap((d) => [d.declared_type, d.effective_type]));
  const label = (t: string) => types.data?.find((x) => x.value === t)?.label || t;

  return (
    <div className="grid gap-6 lg:grid-cols-[1fr_1.4fr]">
      <Card>
        <CardHeader>
          <CardTitle>Document checklist</CardTitle>
          <CardDescription>Documents are checked automatically after you submit. Category labels you choose are verified by the system.</CardDescription>
        </CardHeader>
        <CardContent>
          <ul className="space-y-2.5">
            {reqs.data?.map((r) => {
              const done = r.accepted_types.some((t) => uploadedTypes.has(t));
              return (
                <li key={r.id} className="flex gap-2.5 text-sm">
                  {done ? <CheckCircle2 className="mt-0.5 size-4 shrink-0 text-success" /> : <Circle className="mt-0.5 size-4 shrink-0 text-muted-foreground" />}
                  <div>
                    <p className="font-medium leading-tight">
                      {r.name}{" "}
                      <Badge variant={r.level === "mandatory" ? "danger" : r.level === "conditional" ? "warning" : "neutral"} className="ml-1 capitalize">{r.level}</Badge>
                    </p>
                    {r.description && <p className="text-xs text-muted-foreground">{r.description}</p>}
                  </div>
                </li>
              );
            })}
          </ul>
        </CardContent>
      </Card>

      <div className="space-y-4">
        {editable && (
          <Card>
            <CardHeader><CardTitle>Upload a document</CardTitle><CardDescription>PDF, JPG or PNG{maxMb ? ` up to ${maxMb} MB` : ""}. Files are stored privately and are never publicly accessible.</CardDescription></CardHeader>
            <CardContent className="space-y-3">
              <div className="grid gap-3 sm:grid-cols-2">
                <Field label="Document type">
                  <NativeSelect value={docType} onChange={(e) => setDocType(e.target.value)}>
                    {types.data?.map((t) => <option key={t.value} value={t.value}>{t.label}</option>)}
                  </NativeSelect>
                </Field>
                <Field label="Belongs to">
                  <NativeSelect value={belongsTo} onChange={(e) => setBelongsTo(e.target.value)}>
                    <option value="student">Student</option>
                    <option value="co_applicant">Co-applicant / parent</option>
                  </NativeSelect>
                </Field>
              </div>
              <label className={cn("flex cursor-pointer flex-col items-center justify-center gap-1 rounded-lg border-2 border-dashed px-4 py-6 text-center text-sm", file ? "border-primary/40 bg-accent/40" : "hover:bg-muted/50")}>
                <FileUp className="size-5 text-muted-foreground" />
                <span className="font-medium">{file ? file.name : "Choose a file"}</span>
                <span className="text-xs text-muted-foreground">{file ? bytes(file.size) : "Click to browse"}</span>
                {tooLarge(file, maxMb) && <span className="text-xs font-medium text-destructive">This file is over the {maxMb} MB limit. Choose a smaller one.</span>}
                <input ref={inputRef} type="file" accept={ACCEPT} className="sr-only" onChange={(e) => setFile(e.target.files?.[0] || null)} />
              </label>
              <Button onClick={upload} disabled={!file || tooLarge(file, maxMb)} loading={busy} className="w-full"><FileUp /> Upload</Button>
            </CardContent>
          </Card>
        )}

        <Card>
          <CardHeader><CardTitle>Uploaded documents ({documents.length})</CardTitle></CardHeader>
          <CardContent className="p-0">
            {!documents.length ? <p className="px-5 pb-5 text-sm text-muted-foreground">No documents uploaded yet.</p> : (
              <ul className="divide-y">
                {documents.map((d) => (
                  <li key={d.id} className="flex flex-wrap items-center gap-3 px-5 py-3">
                    <div className="min-w-0 flex-1">
                      <p className="truncate text-sm font-medium">{d.current_version?.original_filename}</p>
                      <p className="text-xs text-muted-foreground">
                        {label(d.declared_type)} · {d.belongs_to === "student" ? "Student" : "Co-applicant"} · v{d.current_version_no} · {bytes(d.current_version?.size_bytes)} · {date(d.current_version?.uploaded_at)}
                      </p>
                      {d.status === "REPLACEMENT_REQUESTED" && <p className="mt-1 flex items-center gap-1 text-xs font-medium text-warning"><AlertTriangle className="size-3" /> Replacement requested by loan officer</p>}
                      {d.type_mismatch && <p className="mt-1 text-xs text-warning">The system identified this as: {d.effective_type_label}</p>}
                    </div>
                    <div className="flex gap-1">
                      <Button size="icon" variant="ghost" asChild aria-label="Preview"><a href={`/api/documents/${d.id}/preview`} target="_blank" rel="noreferrer"><Eye /></a></Button>
                      {editable && <Button size="icon" variant="ghost" onClick={() => setReplacing(d)} aria-label="Replace"><RefreshCw /></Button>}
                      {editable && <Button size="icon" variant="ghost" onClick={() => remove(d)} aria-label="Remove"><Trash2 className="text-destructive" /></Button>}
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </CardContent>
        </Card>
      </div>
      <ReplaceDialog doc={replacing} maxMb={maxMb} onClose={() => setReplacing(null)} onDone={onChange} />
    </div>
  );
}

function ReplaceDialog({ doc, maxMb, onClose, onDone }: { doc: AppDocument | null; maxMb: number | undefined; onClose: () => void; onDone: () => void }) {
  const [file, setFile] = useState<File | null>(null);
  const [reason, setReason] = useState("Updated document");
  const [busy, setBusy] = useState(false);
  async function submit() {
    if (!doc || !file) return;
    setBusy(true);
    const fd = new FormData();
    fd.append("file", file);
    fd.append("reason", reason);
    try {
      await api.upload(`/documents/${doc.id}/replace`, fd);
      toast.success("Replacement uploaded. Previous version is kept for the record.");
      setFile(null);
      onClose();
      onDone();
    } catch (e) {
      toast.error(errorMessage(e));
    } finally {
      setBusy(false);
    }
  }
  return (
    <Dialog open={!!doc} onOpenChange={(o) => !o && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Replace document</DialogTitle>
          <DialogDescription>Upload a new version of {doc?.current_version?.original_filename}. The previous version is retained.</DialogDescription>
        </DialogHeader>
        <Input type="file" accept={ACCEPT} onChange={(e) => setFile(e.target.files?.[0] || null)} />
        {tooLarge(file, maxMb) && <p className="text-xs font-medium text-destructive">This file is over the {maxMb} MB limit. Choose a smaller one.</p>}
        <Field label="Reason"><Input value={reason} onChange={(e) => setReason(e.target.value)} /></Field>
        <DialogFooter>
          <Button variant="outline" onClick={onClose}>Cancel</Button>
          <Button onClick={submit} disabled={!file || tooLarge(file, maxMb)} loading={busy}>Upload replacement</Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
