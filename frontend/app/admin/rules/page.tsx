"use client";
import { useState } from "react";
import { Pencil, Plus } from "lucide-react";
import { toast } from "sonner";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Alert } from "@/components/ui/misc";
import { Input, NativeSelect } from "@/components/ui/input";
import { Field } from "@/components/ui/label";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { EmptyState, LoadingBlock, PageHeader } from "@/components/common";
import { SeverityBadge } from "@/components/status";
import { Checkbox, FormDialog } from "@/components/admin/form-dialog";
import { useApi } from "@/hooks/use-api";
import { api } from "@/lib/api";
import { datetime } from "@/lib/utils";
import type { LoanProductAdmin } from "@/types";

interface Rule {
  id: string; code: string; name: string; description: string | null; scope: "eligibility" | "qc"; category: string;
  config: Record<string, unknown>; severity: string; loan_product_id: string | null; is_active: boolean; version: number; updated_at: string;
}
interface MetricCatalog { metrics: { key: string; label: string; unit: string }[]; operators: string[] }

const OP_LABEL: Record<string, string> = { gte: "≥", gt: ">", lte: "≤", lt: "<", eq: "=", ne: "≠", in: "in", not_in: "not in", between: "between", is_true: "is true", is_false: "is false" };
const TOLERANCE_LABEL: Record<string, [string, string]> = {
  name_pass: ["Name match: pass at similarity", "0–1. Names at or above this score are treated as the same person."],
  name_warn: ["Name match: warn at similarity", "Between warn and pass the name needs manual review; below warn it fails."],
  org_pass: ["Institution match threshold", "0–1 similarity between institution names."],
  course_pass: ["Course match threshold", "0–1 similarity between course names."],
  percentage_abs: ["Academic % tolerance (points)", "Absolute difference allowed between declared and extracted percentage."],
  income_pct_warn: ["Income difference: warn", "Fraction, e.g. 0.10 = 10%."],
  income_pct_fail: ["Income difference: fail", "Fraction, e.g. 0.25 = 25%."],
  fee_pct: ["Fee difference tolerance", "Fraction of the fee total."],
};
const BLANK = { code: "", name: "", description: "", category: "academic", severity: "medium", metric: "", operator: "gte", value: "", value2: "", when: "", loan_product_id: "", is_active: true };

function formatValue(c: Record<string, unknown>) {
  const v = c.value;
  if (Array.isArray(v)) return v.join(" – ");
  return v === undefined ? "" : String(v);
}

export default function RulesPage() {
  const rules = useApi<Rule[]>("/admin/rules");
  const catalog = useApi<MetricCatalog>("/eligibility/metrics");
  const products = useApi<LoanProductAdmin[]>("/admin/loan-products");
  const [editing, setEditing] = useState<Rule | "new" | null>(null);
  const [form, setForm] = useState(BLANK);
  const [tolRule, setTolRule] = useState<Rule | null>(null);
  const [tol, setTol] = useState<Record<string, string>>({});

  const eligibility = (rules.data ?? []).filter((r) => r.scope === "eligibility");
  const qcRules = (rules.data ?? []).filter((r) => r.scope === "qc");
  const metricLabel = (k: unknown) => catalog.data?.metrics.find((m) => m.key === k)?.label ?? String(k);

  function open(r: Rule | "new") {
    setEditing(r);
    if (r === "new") return setForm({ ...BLANK, metric: catalog.data?.metrics[0]?.key ?? "" });
    const v = r.config.value;
    setForm({
      code: r.code, name: r.name, description: r.description ?? "", category: r.category, severity: r.severity, metric: String(r.config.metric ?? ""),
      operator: String(r.config.operator ?? "gte"),
      value: Array.isArray(v) ? (r.config.operator === "between" ? String(v[0]) : v.join(", ")) : v === undefined ? "" : String(v),
      value2: Array.isArray(v) && r.config.operator === "between" ? String(v[1]) : "", when: r.config.when ? JSON.stringify(r.config.when) : "", loan_product_id: r.loan_product_id ?? "", is_active: r.is_active,
    });
  }

  function parseScalar(s: string): unknown {
    const t = s.trim();
    if (t !== "" && !Number.isNaN(Number(t))) return Number(t);
    if (t === "true" || t === "false") return t === "true";
    return t;
  }

  async function save() {
    const config: Record<string, unknown> = { metric: form.metric, operator: form.operator };
    if (form.operator === "between") config.value = [parseScalar(form.value), parseScalar(form.value2)];
    else if (form.operator === "in" || form.operator === "not_in") config.value = form.value.split(",").map((s) => parseScalar(s));
    else if (!["is_true", "is_false"].includes(form.operator)) config.value = parseScalar(form.value);
    if (form.when.trim()) {
      try { config.when = JSON.parse(form.when); } catch { throw new Error("Applies-when condition must be valid JSON"); }
    }
    const body = { code: form.code, name: form.name, description: form.description || null, scope: "eligibility", category: form.category, config, severity: form.severity, loan_product_id: form.loan_product_id || null, is_active: form.is_active };
    if (editing === "new") await api.post("/admin/rules", body);
    else await api.put(`/admin/rules/${(editing as Rule).id}`, body);
    toast.success("Rule saved. It applies to the next eligibility run.");
    rules.reload();
  }

  function openTol(r: Rule) {
    setTolRule(r);
    setTol(Object.fromEntries(Object.entries(r.config).map(([k, v]) => [k, String(v)])));
  }
  async function saveTol() {
    const config: Record<string, number> = {};
    for (const [k, v] of Object.entries(tol)) {
      const n = Number(v);
      if (Number.isNaN(n) || n < 0) throw new Error(`${TOLERANCE_LABEL[k]?.[0] ?? k} must be a non-negative number`);
      config[k] = n;
    }
    if (config.name_warn > config.name_pass) throw new Error("Name warn threshold must not exceed the pass threshold");
    const r = tolRule!;
    await api.put(`/admin/rules/${r.id}`, { code: r.code, name: r.name, description: r.description, scope: r.scope, category: r.category, config, severity: r.severity, loan_product_id: r.loan_product_id, is_active: r.is_active });
    toast.success("QC tolerances updated. They apply to the next QC run.");
    rules.reload();
  }

  return (
    <>
      <PageHeader title="Validation rules" description="Configurable eligibility criteria and QC tolerances. Rules are versioned; every change is audited."
        actions={<Button onClick={() => open("new")} disabled={!catalog.data}><Plus /> New eligibility rule</Button>} />
      <Alert variant="info" className="mb-4">Eligibility results are advisory. They never sanction or reject a loan; only authorised bank personnel record that decision.</Alert>

      <Card className="mb-6">
        <CardHeader><CardTitle className="text-base">Eligibility rules</CardTitle><CardDescription>Evaluated against verified document values first, then declared form values. Missing data makes a rule unresolved, never passed.</CardDescription></CardHeader>
        {rules.loading && !rules.data ? <div className="p-4"><LoadingBlock /></div> : !eligibility.length ? <EmptyState title="No eligibility rules" /> : (
          <Table>
            <TableHeader><TableRow><TableHead>Rule</TableHead><TableHead>Criterion</TableHead><TableHead>Severity</TableHead><TableHead>Scope</TableHead><TableHead>Version</TableHead><TableHead className="w-10" /></TableRow></TableHeader>
            <TableBody>
              {eligibility.map((r) => (
                <TableRow key={r.id} className={r.is_active ? undefined : "opacity-50"}>
                  <TableCell><div className="font-medium">{r.name}</div><div className="text-xs text-muted-foreground">{r.code} · {r.category}{!r.is_active && " · inactive"}</div></TableCell>
                  <TableCell className="text-sm">
                    {metricLabel(r.config.metric)} <span className="font-semibold">{OP_LABEL[String(r.config.operator)] ?? String(r.config.operator)}</span> {formatValue(r.config)}
                    {r.config.when ? <div className="font-mono text-xs text-muted-foreground">when {JSON.stringify(r.config.when)}</div> : null}
                  </TableCell>
                  <TableCell><SeverityBadge severity={r.severity} /></TableCell>
                  <TableCell className="text-sm">{r.loan_product_id ? products.data?.find((p) => p.id === r.loan_product_id)?.code ?? "Product" : "All products"}</TableCell>
                  <TableCell className="text-xs text-muted-foreground">v{r.version}<div>{datetime(r.updated_at)}</div></TableCell>
                  <TableCell><Button variant="ghost" size="icon" aria-label={`Edit ${r.name}`} onClick={() => open(r)}><Pencil /></Button></TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        )}
      </Card>

      {qcRules.map((r) => (
        <Card key={r.id}>
          <CardHeader className="flex-row items-start justify-between space-y-0">
            <div><CardTitle className="text-base">{r.name}</CardTitle><CardDescription>{r.description}</CardDescription></div>
            <div className="flex items-center gap-2"><Badge variant="outline">v{r.version}</Badge><Button size="sm" variant="outline" onClick={() => openTol(r)}><Pencil /> Edit</Button></div>
          </CardHeader>
          <CardContent className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            {Object.entries(r.config).map(([k, v]) => (
              <div key={k} className="rounded-md border px-3 py-2"><div className="text-xs text-muted-foreground">{TOLERANCE_LABEL[k]?.[0] ?? k}</div><div className="font-semibold">{String(v)}</div></div>
            ))}
          </CardContent>
        </Card>
      ))}

      <FormDialog wide open={!!editing} onOpenChange={(o) => !o && setEditing(null)} title={editing === "new" ? "New eligibility rule" : "Edit eligibility rule"} onSubmit={save}>
        <div className="grid gap-3 sm:grid-cols-2">
          <Field label="Code" hint="Lowercase, e.g. min_income" required><Input value={form.code} onChange={(e) => setForm({ ...form, code: e.target.value })} required /></Field>
          <Field label="Name" required><Input value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} required /></Field>
        </div>
        <Field label="Description"><Input value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} /></Field>
        <Field label="Metric" required>
          <NativeSelect value={form.metric} onChange={(e) => setForm({ ...form, metric: e.target.value })}>
            {(catalog.data?.metrics ?? []).map((m) => <option key={m.key} value={m.key}>{m.label} ({m.unit})</option>)}
          </NativeSelect>
        </Field>
        <div className="grid gap-3 sm:grid-cols-3">
          <Field label="Operator" required>
            <NativeSelect value={form.operator} onChange={(e) => setForm({ ...form, operator: e.target.value })}>
              {(catalog.data?.operators ?? []).map((o) => <option key={o} value={o}>{OP_LABEL[o] ?? o}</option>)}
            </NativeSelect>
          </Field>
          {!["is_true", "is_false"].includes(form.operator) && (
            <Field label={form.operator === "between" ? "Minimum" : form.operator.endsWith("in") ? "Values (comma separated)" : "Value"} required>
              <Input value={form.value} onChange={(e) => setForm({ ...form, value: e.target.value })} required />
            </Field>
          )}
          {form.operator === "between" && <Field label="Maximum" required><Input value={form.value2} onChange={(e) => setForm({ ...form, value2: e.target.value })} required /></Field>}
        </div>
        <div className="grid gap-3 sm:grid-cols-3">
          <Field label="Category" required><Input value={form.category} onChange={(e) => setForm({ ...form, category: e.target.value })} required /></Field>
          <Field label="Severity">
            <NativeSelect value={form.severity} onChange={(e) => setForm({ ...form, severity: e.target.value })}>
              {["info", "low", "medium", "high", "critical"].map((s) => <option key={s} value={s}>{s}</option>)}
            </NativeSelect>
          </Field>
          <Field label="Loan product">
            <NativeSelect value={form.loan_product_id} onChange={(e) => setForm({ ...form, loan_product_id: e.target.value })}>
              <option value="">All products</option>
              {(products.data ?? []).map((p) => <option key={p.id} value={p.id}>{p.code}</option>)}
            </NativeSelect>
          </Field>
        </div>
        <Field label="Applies when (optional JSON)" hint='e.g. {"field": "collateral_required", "op": "truthy"}. When false the rule is reported as not applicable.'>
          <Input className="font-mono text-xs" value={form.when} onChange={(e) => setForm({ ...form, when: e.target.value })} />
        </Field>
        <Checkbox label="Active" checked={form.is_active} onChange={(v) => setForm({ ...form, is_active: v })} />
      </FormDialog>

      <FormDialog open={!!tolRule} onOpenChange={(o) => !o && setTolRule(null)} title="Edit QC tolerances" description="Tighter thresholds send more applications to manual review. They never allow a failed pipeline to PASS." onSubmit={saveTol}>
        {Object.keys(tol).map((k) => (
          <Field key={k} label={TOLERANCE_LABEL[k]?.[0] ?? k} hint={TOLERANCE_LABEL[k]?.[1]}>
            <Input type="number" step="0.01" min={0} value={tol[k]} onChange={(e) => setTol({ ...tol, [k]: e.target.value })} />
          </Field>
        ))}
      </FormDialog>
    </>
  );
}
