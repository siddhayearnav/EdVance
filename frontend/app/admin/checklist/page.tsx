"use client";
import { useState } from "react";
import { Pencil, Plus, PowerOff } from "lucide-react";
import { toast } from "sonner";
import { Card } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Input, NativeSelect, Textarea } from "@/components/ui/input";
import { Field } from "@/components/ui/label";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { EmptyState, LoadingBlock, PageHeader } from "@/components/common";
import { Checkbox, FormDialog } from "@/components/admin/form-dialog";
import { useApi } from "@/hooks/use-api";
import { api } from "@/lib/api";
import type { LoanProductAdmin } from "@/types";

interface Requirement {
  id: string; loan_product_id: string | null; code: string; name: string; description: string | null; accepted_types: string[];
  level: "mandatory" | "optional" | "conditional"; condition: Record<string, unknown> | null; required_fields: string[]; min_count: number;
  max_age_days: number | null; is_active: boolean; sort_order: number;
}

const BLANK = { code: "", name: "", description: "", accepted_types: [] as string[], level: "mandatory", condition: "", required_fields: "", min_count: 1, max_age_days: "", is_active: true, sort_order: 100, loan_product_id: "" };
const LEVEL_VARIANT = { mandatory: "danger", conditional: "warning", optional: "neutral" } as const;

export default function ChecklistPage() {
  const reqs = useApi<Requirement[]>("/admin/requirements");
  const types = useApi<{ value: string; label: string }[]>("/catalog/document-types");
  const products = useApi<LoanProductAdmin[]>("/admin/loan-products");
  const [editing, setEditing] = useState<Requirement | "new" | null>(null);
  const [form, setForm] = useState(BLANK);
  const [deactivate, setDeactivate] = useState<Requirement | null>(null);
  const typeLabel = (t: string) => types.data?.find((x) => x.value === t)?.label ?? t;
  const productName = (id: string | null) => (id ? products.data?.find((p) => p.id === id)?.code ?? "Product" : "All products");

  function open(r: Requirement | "new") {
    setEditing(r);
    setForm(r === "new" ? BLANK : {
      code: r.code, name: r.name, description: r.description ?? "", accepted_types: r.accepted_types, level: r.level,
      condition: r.condition ? JSON.stringify(r.condition, null, 2) : "", required_fields: r.required_fields.join(", "), min_count: r.min_count,
      max_age_days: r.max_age_days?.toString() ?? "", is_active: r.is_active, sort_order: r.sort_order, loan_product_id: r.loan_product_id ?? "",
    });
  }

  async function save() {
    let condition: unknown = null;
    if (form.condition.trim()) {
      try { condition = JSON.parse(form.condition); } catch { throw new Error("Condition must be valid JSON"); }
    }
    const body = {
      code: form.code, name: form.name, description: form.description || null, accepted_types: form.accepted_types, level: form.level, condition,
      required_fields: form.required_fields.split(",").map((s) => s.trim()).filter(Boolean), min_count: Number(form.min_count),
      max_age_days: form.max_age_days ? Number(form.max_age_days) : null, is_active: form.is_active, sort_order: Number(form.sort_order),
      loan_product_id: form.loan_product_id || null,
    };
    if (editing === "new") await api.post("/admin/requirements", body);
    else await api.put(`/admin/requirements/${(editing as Requirement).id}`, body);
    toast.success("Checklist requirement saved. It applies to the next QC run.");
    reqs.reload();
  }

  return (
    <>
      <PageHeader title="Document checklist" description="Which documents each application needs. Product-specific items override global items with the same code."
        actions={<Button onClick={() => open("new")}><Plus /> New requirement</Button>} />
      <Card>
        {reqs.loading && !reqs.data ? <div className="p-4"><LoadingBlock /></div> : !reqs.data?.length ? <EmptyState title="No requirements configured" /> : (
          <Table>
            <TableHeader><TableRow><TableHead>Requirement</TableHead><TableHead>Level</TableHead><TableHead>Accepted documents</TableHead><TableHead>Applies to</TableHead><TableHead>Rules</TableHead><TableHead className="w-24" /></TableRow></TableHeader>
            <TableBody>
              {reqs.data.map((r) => (
                <TableRow key={r.id} className={r.is_active ? undefined : "opacity-50"}>
                  <TableCell><div className="font-medium">{r.name}</div><div className="text-xs text-muted-foreground">{r.code}{!r.is_active && " · inactive"}</div></TableCell>
                  <TableCell><Badge variant={LEVEL_VARIANT[r.level]}>{r.level}</Badge></TableCell>
                  <TableCell className="text-sm">{r.accepted_types.map(typeLabel).join(", ")}</TableCell>
                  <TableCell className="text-sm">{productName(r.loan_product_id)}</TableCell>
                  <TableCell className="text-xs text-muted-foreground">
                    {r.min_count > 1 && <div>At least {r.min_count}</div>}
                    {r.max_age_days && <div>Not older than {r.max_age_days} days</div>}
                    {r.required_fields.length > 0 && <div>Fields: {r.required_fields.join(", ")}</div>}
                    {r.condition && <div className="font-mono">when {JSON.stringify(r.condition)}</div>}
                  </TableCell>
                  <TableCell className="text-right">
                    <Button variant="ghost" size="icon" aria-label={`Edit ${r.name}`} onClick={() => open(r)}><Pencil /></Button>
                    {r.is_active && <Button variant="ghost" size="icon" aria-label={`Deactivate ${r.name}`} onClick={() => setDeactivate(r)}><PowerOff /></Button>}
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        )}
      </Card>

      <FormDialog wide open={!!editing} onOpenChange={(o) => !o && setEditing(null)} title={editing === "new" ? "New checklist requirement" : "Edit checklist requirement"} onSubmit={save}>
        <div className="grid gap-3 sm:grid-cols-2">
          <Field label="Code" hint="Lowercase, e.g. income_proof" required><Input value={form.code} onChange={(e) => setForm({ ...form, code: e.target.value })} required /></Field>
          <Field label="Name" required><Input value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} required /></Field>
        </div>
        <Field label="Description"><Input value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} /></Field>
        <div className="grid gap-3 sm:grid-cols-3">
          <Field label="Level" required>
            <NativeSelect value={form.level} onChange={(e) => setForm({ ...form, level: e.target.value })}>
              <option value="mandatory">Mandatory</option><option value="conditional">Conditional</option><option value="optional">Optional</option>
            </NativeSelect>
          </Field>
          <Field label="Loan product">
            <NativeSelect value={form.loan_product_id} onChange={(e) => setForm({ ...form, loan_product_id: e.target.value })}>
              <option value="">All products</option>
              {(products.data ?? []).map((p) => <option key={p.id} value={p.id}>{p.code}</option>)}
            </NativeSelect>
          </Field>
          <Field label="Sort order"><Input type="number" value={form.sort_order} onChange={(e) => setForm({ ...form, sort_order: Number(e.target.value) })} /></Field>
        </div>
        <Field label="Accepted document types" required>
          <div className="grid grid-cols-2 gap-1.5 rounded-md border p-3">
            {(types.data ?? []).map((t) => (
              <Checkbox key={t.value} label={t.label} checked={form.accepted_types.includes(t.value)}
                onChange={(v) => setForm({ ...form, accepted_types: v ? [...form.accepted_types, t.value] : form.accepted_types.filter((x) => x !== t.value) })} />
            ))}
          </div>
        </Field>
        <div className="grid gap-3 sm:grid-cols-2">
          <Field label="Minimum count"><Input type="number" min={1} max={12} value={form.min_count} onChange={(e) => setForm({ ...form, min_count: Number(e.target.value) })} /></Field>
          <Field label="Maximum age (days)" hint="Leave empty for no limit"><Input type="number" min={1} value={form.max_age_days} onChange={(e) => setForm({ ...form, max_age_days: e.target.value })} /></Field>
        </div>
        <Field label="Required extracted fields" hint="Comma separated, e.g. full_name, date_of_birth"><Input value={form.required_fields} onChange={(e) => setForm({ ...form, required_fields: e.target.value })} /></Field>
        {form.level === "conditional" && (
          <Field label="Condition (JSON)" hint='e.g. {"field": "co_applicant.occupation_type", "op": "eq", "value": "salaried"}. Operators: eq, ne, in, not_in, truthy, falsy; combine with {"all": [...]} or {"any": [...]}'>
            <Textarea rows={4} className="font-mono text-xs" value={form.condition} onChange={(e) => setForm({ ...form, condition: e.target.value })} />
          </Field>
        )}
        <Checkbox label="Active" checked={form.is_active} onChange={(v) => setForm({ ...form, is_active: v })} />
      </FormDialog>

      <FormDialog open={!!deactivate} onOpenChange={(o) => !o && setDeactivate(null)} title={`Deactivate ${deactivate?.name ?? ""}`} submitLabel="Deactivate"
        onSubmit={async () => { await api.del(`/admin/requirements/${deactivate!.id}`); toast.success("Requirement deactivated"); reqs.reload(); }}>
        <p className="text-sm text-muted-foreground">The requirement stops applying to new QC runs. Existing reports keep their history, and the change is audited.</p>
      </FormDialog>
    </>
  );
}
