"use client";
import { useState } from "react";
import { Gavel, Play } from "lucide-react";
import { toast } from "sonner";
import { Card, CardContent, CardDescription, CardHeader, CardTitle, CardFooter } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Input, NativeSelect, Textarea } from "@/components/ui/input";
import { Field } from "@/components/ui/label";
import { Alert } from "@/components/ui/misc";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { EmptyState, ErrorText, KeyValue } from "@/components/common";
import { CheckBadge } from "@/components/status";
import { useApi } from "@/hooks/use-api";
import { api, errorMessage } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { datetime, money } from "@/lib/utils";
import type { Application, Eligibility } from "@/types";

const OUTCOME = {
  MEETS_CRITERIA: { label: "Meets configured criteria", variant: "success" as const },
  DOES_NOT_MEET: { label: "Does not meet criteria", variant: "danger" as const },
  UNRESOLVED: { label: "Unresolved criteria", variant: "warning" as const },
};

function fmt(v: unknown, unit?: string): string {
  if (v === null || v === undefined) return "—";
  if (typeof v === "boolean") return v ? "Yes" : "No";
  if (unit === "INR" && typeof v === "number") return money(v);
  if (unit === "ratio" && typeof v === "number") return v.toFixed(2);
  if (Array.isArray(v)) return v.join(" – ");
  return String(v);
}

export function EligibilityPanel({ app, canAct, onChange }: { app: Application; canAct: boolean; onChange: () => void }) {
  const { data, reload } = useApi<{ current: Eligibility | null; history: Eligibility[] }>(`/applications/${app.id}/eligibility`, [app.status]);
  const { user } = useAuth();
  const [notes, setNotes] = useState("");
  const [busy, setBusy] = useState(false);
  const ready = ["QC_CLEARED", "ELIGIBILITY_ASSESSED"].includes(app.status);

  async function run() {
    setBusy(true);
    try {
      await api.post(`/applications/${app.id}/eligibility/run`, { notes: notes || null });
      toast.success("Eligibility assessment completed");
      setNotes("");
      reload();
      onChange();
    } catch (e) {
      toast.error(errorMessage(e));
    } finally {
      setBusy(false);
    }
  }
  const cur = data?.current;
  return (
    <div className="space-y-6">
      <Card>
        <CardHeader>
          <CardTitle>Eligibility assessment</CardTitle>
          <CardDescription>Evaluates the bank&apos;s active, configurable rules. Verified document values take precedence over self-declared values. Advisory only; it never sanctions a loan.</CardDescription>
        </CardHeader>
        <CardContent className="space-y-3">
          {!ready && <Alert variant="info">Eligibility can be assessed once the quality check is cleared (PASS or manual review completed). Current status: {app.status}.</Alert>}
          {ready && canAct && (
            <div className="flex flex-col gap-3 sm:flex-row sm:items-end">
              <Field label="Assessment notes (optional)" className="flex-1"><Input value={notes} onChange={(e) => setNotes(e.target.value)} /></Field>
              <Button onClick={run} loading={busy}><Play /> {cur ? "Re-run assessment" : "Run assessment"}</Button>
            </div>
          )}
          {ready && !canAct && user?.role !== "admin" && <p className="text-sm text-muted-foreground">Assign this application to yourself to run the assessment.</p>}
        </CardContent>
      </Card>
      {!cur ? (ready ? <Card><EmptyState title="Not assessed yet" /></Card> : null) : (
        <>
          <Card>
            <CardHeader className="flex-row flex-wrap items-start justify-between gap-3">
              <div>
                <CardTitle>Result</CardTitle>
                <CardDescription>Run by {cur.run_by} · {datetime(cur.created_at)}{cur.notes && ` · ${cur.notes}`}</CardDescription>
              </div>
              <Badge variant={OUTCOME[cur.outcome].variant} className="text-sm">{OUTCOME[cur.outcome].label}</Badge>
            </CardHeader>
            <CardContent className="space-y-4">
              <KeyValue cols={3} items={[["Passed", String(cur.passed_count)], ["Failed", String(cur.failed_count)], ["Unresolved", String(cur.unresolved_count)], ["Requested amount", money(app.requested_amount)], ["Indicative eligible amount", money(cur.recommended_amount)], ["Loan product", app.loan_product?.name]]} />
              <p className="text-xs text-muted-foreground">{cur.disclaimer}</p>
            </CardContent>
          </Card>
          <Card>
            <CardHeader><CardTitle>Rule-wise results</CardTitle></CardHeader>
            <CardContent className="p-0">
              <Table>
                <TableHeader><TableRow><TableHead>Rule</TableHead><TableHead>Criterion</TableHead><TableHead>Actual</TableHead><TableHead>Outcome</TableHead><TableHead>Explanation</TableHead></TableRow></TableHeader>
                <TableBody>
                  {cur.rule_results.map((r) => (
                    <TableRow key={r.code} className="align-top">
                      <TableCell className="min-w-[180px]"><p className="font-medium">{r.name}</p><p className="text-xs capitalize text-muted-foreground">{r.category} · {r.severity}</p></TableCell>
                      <TableCell className="whitespace-nowrap font-mono text-xs">{r.metric} {r.operator} {fmt(r.expected)}</TableCell>
                      <TableCell className="whitespace-nowrap">{fmt(r.actual, cur.metrics[r.metric]?.unit)}</TableCell>
                      <TableCell><CheckBadge status={r.outcome} /></TableCell>
                      <TableCell className="min-w-[260px] text-sm text-muted-foreground">{r.explanation}</TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </CardContent>
          </Card>
          <Card>
            <CardHeader><CardTitle>Computed metrics</CardTitle></CardHeader>
            <CardContent className="p-0">
              <Table>
                <TableHeader><TableRow><TableHead>Metric</TableHead><TableHead>Value</TableHead><TableHead>Source</TableHead></TableRow></TableHeader>
                <TableBody>{Object.entries(cur.metrics).map(([k, m]) => <TableRow key={k}><TableCell>{m.label}</TableCell><TableCell className="tabular">{fmt(m.value, m.unit)}</TableCell><TableCell className="text-sm text-muted-foreground">{m.source}</TableCell></TableRow>)}</TableBody>
              </Table>
            </CardContent>
          </Card>
        </>
      )}
    </div>
  );
}

interface Decision { decision: string; sanctioned_amount: number | null; interest_rate: number | null; tenure_months: number | null; conditions: string | null; reason: string; created_at: string; decided_by: string; disbursements?: { id: string; tranche_no: number; amount: number; payee: string; scheduled_date: string; status: string }[] }

export function DecisionPanel({ app, canAct, onChange }: { app: Application; canAct: boolean; onChange: () => void }) {
  const { user } = useAuth();
  const { data: decision, reload } = useApi<Decision | null>(`/applications/${app.id}/decision`, [app.status]);
  const [form, setForm] = useState({ decision: "SANCTIONED", sanctioned_amount: String(app.requested_amount || ""), interest_rate: String(app.loan_product?.interest_rate ?? ""), tenure_months: String(app.tenure_months || app.loan_product?.max_tenure_months || ""), conditions: "", reason: "" });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [disb, setDisb] = useState({ amount: "", payee: app.institution_name || "", scheduled_date: "" });

  async function submit() {
    if (!window.confirm(`Record final decision: ${form.decision}? This cannot be undone.`)) return;
    setBusy(true);
    setError(null);
    try {
      const body = form.decision === "SANCTIONED"
        ? { decision: form.decision, sanctioned_amount: Number(form.sanctioned_amount), interest_rate: Number(form.interest_rate), tenure_months: Number(form.tenure_months), conditions: form.conditions || null, reason: form.reason }
        : { decision: form.decision, reason: form.reason };
      await api.post(`/applications/${app.id}/decision`, body);
      toast.success("Decision recorded");
      reload();
      onChange();
    } catch (e) {
      setError(errorMessage(e));
    } finally {
      setBusy(false);
    }
  }
  async function addDisbursement() {
    try {
      await api.post(`/applications/${app.id}/disbursements`, { amount: Number(disb.amount), payee: disb.payee, scheduled_date: disb.scheduled_date });
      toast.success("Disbursement scheduled");
      setDisb({ ...disb, amount: "", scheduled_date: "" });
      reload();
    } catch (e) {
      toast.error(errorMessage(e));
    }
  }

  if (decision) {
    return (
      <div className="space-y-6">
        <Card>
          <CardHeader className="flex-row items-start justify-between"><div><CardTitle>Lending decision</CardTitle><CardDescription>Recorded by {decision.decided_by} · {datetime(decision.created_at)}</CardDescription></div><Badge variant={decision.decision === "SANCTIONED" ? "success" : "danger"} className="text-sm">{decision.decision}</Badge></CardHeader>
          <CardContent><KeyValue cols={3} items={[["Sanctioned amount", money(decision.sanctioned_amount)], ["Interest rate", decision.interest_rate !== null ? `${decision.interest_rate}%` : "—"], ["Tenure", decision.tenure_months ? `${decision.tenure_months} months` : "—"], ["Conditions", decision.conditions], ["Reason", decision.reason]]} /></CardContent>
        </Card>
        {decision.decision === "SANCTIONED" && (
          <Card>
            <CardHeader><CardTitle>Disbursement schedule</CardTitle><CardDescription>Tranches paid to the institution</CardDescription></CardHeader>
            <CardContent className="space-y-4">
              {decision.disbursements?.length ? (
                <Table><TableHeader><TableRow><TableHead>#</TableHead><TableHead>Amount</TableHead><TableHead>Payee</TableHead><TableHead>Date</TableHead><TableHead>Status</TableHead></TableRow></TableHeader>
                  <TableBody>{decision.disbursements.map((d) => <TableRow key={d.id}><TableCell>{d.tranche_no}</TableCell><TableCell>{money(d.amount)}</TableCell><TableCell>{d.payee}</TableCell><TableCell>{d.scheduled_date}</TableCell><TableCell className="capitalize">{d.status}</TableCell></TableRow>)}</TableBody></Table>
              ) : <p className="text-sm text-muted-foreground">No disbursements scheduled.</p>}
              {user?.can_record_decisions && (
                <div className="grid gap-3 sm:grid-cols-4 sm:items-end">
                  <Field label="Amount (₹)"><Input type="number" value={disb.amount} onChange={(e) => setDisb({ ...disb, amount: e.target.value })} /></Field>
                  <Field label="Payee"><Input value={disb.payee} onChange={(e) => setDisb({ ...disb, payee: e.target.value })} /></Field>
                  <Field label="Date"><Input type="date" value={disb.scheduled_date} onChange={(e) => setDisb({ ...disb, scheduled_date: e.target.value })} /></Field>
                  <Button variant="outline" onClick={addDisbursement} disabled={!disb.amount || !disb.scheduled_date}>Schedule tranche</Button>
                </div>
              )}
            </CardContent>
          </Card>
        )}
      </div>
    );
  }
  if (app.status !== "ELIGIBILITY_ASSESSED") return <Card><EmptyState icon={Gavel} title="No decision yet" description="A lending decision can be recorded after the eligibility assessment." /></Card>;
  if (user?.role === "admin") return <Card><EmptyState icon={Gavel} title="No decision yet" description="Waiting for the assigned officer to record the lending decision." /></Card>;
  if (!user?.can_record_decisions) return <Alert variant="info" title="Decision authority required">Only officers with decision authority can record the final lending decision. Ask an administrator to reassign this application to an authorised officer.</Alert>;
  if (!canAct) return <Alert variant="info">Assign this application to yourself to record a decision.</Alert>;
  const F = (k: keyof typeof form) => ({ value: form[k], onChange: (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement>) => setForm({ ...form, [k]: e.target.value }) });
  return (
    <Card>
      <CardHeader><CardTitle>Record lending decision</CardTitle><CardDescription>This is the final decision by authorised bank personnel. Automated results are advisory.</CardDescription></CardHeader>
      <CardContent className="grid gap-4 sm:grid-cols-2">
        <Field label="Decision"><NativeSelect {...F("decision")}><option value="SANCTIONED">Sanction</option><option value="REJECTED">Reject</option></NativeSelect></Field>
        {form.decision === "SANCTIONED" && (
          <>
            <Field label="Sanctioned amount (₹)"><Input type="number" {...F("sanctioned_amount")} /></Field>
            <Field label="Interest rate (% p.a.)"><Input type="number" step="0.01" {...F("interest_rate")} /></Field>
            <Field label="Tenure (months)"><Input type="number" {...F("tenure_months")} /></Field>
            <Field label="Conditions" className="sm:col-span-2"><Textarea rows={2} {...F("conditions")} /></Field>
          </>
        )}
        <Field label="Reason / justification" className="sm:col-span-2" required hint="At least 10 characters"><Textarea rows={3} {...F("reason")} /></Field>
        <div className="sm:col-span-2"><ErrorText>{error}</ErrorText></div>
      </CardContent>
      <CardFooter className="justify-end"><Button variant={form.decision === "SANCTIONED" ? "success" : "destructive"} onClick={submit} loading={busy} disabled={form.reason.trim().length < 10}><Gavel /> Record decision</Button></CardFooter>
    </Card>
  );
}
