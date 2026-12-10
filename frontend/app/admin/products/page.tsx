"use client";
import { useState } from "react";
import { Pencil, Plus } from "lucide-react";
import { toast } from "sonner";
import { Card, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Input, NativeSelect, Textarea } from "@/components/ui/input";
import { Field } from "@/components/ui/label";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { EmptyState, LoadingBlock, PageHeader } from "@/components/common";
import { Checkbox, FormDialog } from "@/components/admin/form-dialog";
import { useApi } from "@/hooks/use-api";
import { api } from "@/lib/api";
import { money, titleCase } from "@/lib/utils";
import type { LoanProductAdmin } from "@/types";

interface Institution {
  id: string; name: string; university: string | null; city: string | null; country: string; category: string; is_recognized: boolean;
  courses: { id: string; name: string; level: string; duration_months: number; is_professional: boolean }[];
}

const P_BLANK = { code: "", name: "", description: "", min_amount: "50000", max_amount: "", interest_rate: "", max_tenure_months: "120", moratorium_months: "12", collateral_threshold: "", study_location: "domestic", is_active: true };
const I_BLANK = { name: "", university: "", city: "", country: "India", category: "standard", is_recognized: true };
const C_BLANK = { name: "", level: "undergraduate", duration_months: "48", is_professional: false };

export default function ProductsPage() {
  const products = useApi<LoanProductAdmin[]>("/admin/loan-products");
  const insts = useApi<Institution[]>("/catalog/institutions");
  const [pEdit, setPEdit] = useState<LoanProductAdmin | "new" | null>(null);
  const [p, setP] = useState(P_BLANK);
  const [iEdit, setIEdit] = useState<Institution | "new" | null>(null);
  const [inst, setInst] = useState(I_BLANK);
  const [courseFor, setCourseFor] = useState<Institution | null>(null);
  const [course, setCourse] = useState(C_BLANK);

  function openProduct(x: LoanProductAdmin | "new") {
    setPEdit(x);
    setP(x === "new" ? P_BLANK : {
      code: x.code, name: x.name, description: x.description ?? "", min_amount: String(x.min_amount), max_amount: String(x.max_amount), interest_rate: String(x.interest_rate),
      max_tenure_months: String(x.max_tenure_months), moratorium_months: String(x.moratorium_months), collateral_threshold: x.collateral_threshold?.toString() ?? "",
      study_location: x.study_location, is_active: x.is_active,
    });
  }
  async function saveProduct() {
    const body = {
      ...p, description: p.description || null, min_amount: Number(p.min_amount), max_amount: Number(p.max_amount), interest_rate: Number(p.interest_rate),
      max_tenure_months: Number(p.max_tenure_months), moratorium_months: Number(p.moratorium_months), collateral_threshold: p.collateral_threshold ? Number(p.collateral_threshold) : null,
    };
    if (body.max_amount <= body.min_amount) throw new Error("Maximum amount must be greater than the minimum");
    if (pEdit === "new") await api.post("/admin/loan-products", body);
    else await api.put(`/admin/loan-products/${(pEdit as LoanProductAdmin).id}`, body);
    toast.success("Loan product saved");
    products.reload();
  }
  function openInst(x: Institution | "new") {
    setIEdit(x);
    setInst(x === "new" ? I_BLANK : { name: x.name, university: x.university ?? "", city: x.city ?? "", country: x.country, category: x.category, is_recognized: x.is_recognized });
  }
  async function saveInst() {
    const body = { ...inst, university: inst.university || null, city: inst.city || null };
    if (iEdit === "new") await api.post("/admin/institutions", body);
    else await api.put(`/admin/institutions/${(iEdit as Institution).id}`, body);
    toast.success("Institution saved");
    insts.reload();
  }
  async function saveCourse() {
    await api.post(`/admin/institutions/${courseFor!.id}/courses`, { ...course, duration_months: Number(course.duration_months) });
    toast.success("Course added");
    insts.reload();
  }

  return (
    <>
      <PageHeader title="Loan products and institutions" description="Product limits feed the eligibility engine; the institution list drives the recognised-institution rule."
        actions={<Button onClick={() => openProduct("new")}><Plus /> New product</Button>} />
      <Card className="mb-6">
        <CardHeader><CardTitle className="text-base">Loan products</CardTitle></CardHeader>
        {products.loading && !products.data ? <div className="p-4"><LoadingBlock /></div> : !products.data?.length ? <EmptyState title="No loan products" /> : (
          <Table>
            <TableHeader><TableRow><TableHead>Product</TableHead><TableHead>Amount range</TableHead><TableHead>Rate</TableHead><TableHead>Tenure</TableHead><TableHead>Collateral above</TableHead><TableHead>Status</TableHead><TableHead className="w-10" /></TableRow></TableHeader>
            <TableBody>
              {products.data.map((x) => (
                <TableRow key={x.id}>
                  <TableCell><div className="font-medium">{x.name}</div><div className="text-xs text-muted-foreground">{x.code} · {titleCase(x.study_location)}</div></TableCell>
                  <TableCell className="text-sm">{money(x.min_amount)} – {money(x.max_amount)}</TableCell>
                  <TableCell className="text-sm">{x.interest_rate}%</TableCell>
                  <TableCell className="text-sm">{x.max_tenure_months} months<div className="text-xs text-muted-foreground">{x.moratorium_months} months moratorium</div></TableCell>
                  <TableCell className="text-sm">{x.collateral_threshold != null ? money(x.collateral_threshold) : "Not required"}</TableCell>
                  <TableCell>{x.is_active ? <Badge variant="success">Active</Badge> : <Badge variant="neutral">Inactive</Badge>}</TableCell>
                  <TableCell><Button variant="ghost" size="icon" aria-label={`Edit ${x.name}`} onClick={() => openProduct(x)}><Pencil /></Button></TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        )}
      </Card>

      <Card>
        <CardHeader className="flex-row items-center justify-between space-y-0">
          <div><CardTitle className="text-base">Institutions and courses</CardTitle><CardDescription>Sample reference list for demonstration. Replace with the bank&apos;s approved list in production.</CardDescription></div>
          <Button variant="outline" onClick={() => openInst("new")}><Plus /> New institution</Button>
        </CardHeader>
        {insts.loading && !insts.data ? <div className="p-4"><LoadingBlock /></div> : !insts.data?.length ? <EmptyState title="No institutions" /> : (
          <Table>
            <TableHeader><TableRow><TableHead>Institution</TableHead><TableHead>Category</TableHead><TableHead>Recognised</TableHead><TableHead>Courses</TableHead><TableHead className="w-40" /></TableRow></TableHeader>
            <TableBody>
              {insts.data.map((i) => (
                <TableRow key={i.id}>
                  <TableCell><div className="font-medium">{i.name}</div><div className="text-xs text-muted-foreground">{[i.university, i.city, i.country].filter(Boolean).join(" · ")}</div></TableCell>
                  <TableCell><Badge variant={i.category === "premier" ? "info" : i.category === "unlisted" ? "warning" : "neutral"}>{titleCase(i.category)}</Badge></TableCell>
                  <TableCell>{i.is_recognized ? <Badge variant="success">Yes</Badge> : <Badge variant="danger">No</Badge>}</TableCell>
                  <TableCell className="text-xs">{i.courses.length ? i.courses.map((c) => `${c.name} (${c.duration_months / 12}y)`).join(", ") : <span className="text-muted-foreground">None</span>}</TableCell>
                  <TableCell className="text-right">
                    <Button variant="ghost" size="sm" onClick={() => { setCourse(C_BLANK); setCourseFor(i); }}><Plus /> Course</Button>
                    <Button variant="ghost" size="icon" aria-label={`Edit ${i.name}`} onClick={() => openInst(i)}><Pencil /></Button>
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        )}
      </Card>

      <FormDialog wide open={!!pEdit} onOpenChange={(o) => !o && setPEdit(null)} title={pEdit === "new" ? "New loan product" : "Edit loan product"} onSubmit={saveProduct}>
        <div className="grid gap-3 sm:grid-cols-2">
          <Field label="Code" hint="Uppercase, e.g. EDU-DOM" required><Input value={p.code} onChange={(e) => setP({ ...p, code: e.target.value.toUpperCase() })} required /></Field>
          <Field label="Name" required><Input value={p.name} onChange={(e) => setP({ ...p, name: e.target.value })} required /></Field>
        </div>
        <Field label="Description"><Textarea rows={2} value={p.description} onChange={(e) => setP({ ...p, description: e.target.value })} /></Field>
        <div className="grid gap-3 sm:grid-cols-3">
          <Field label="Minimum amount (₹)" required><Input type="number" min={0} value={p.min_amount} onChange={(e) => setP({ ...p, min_amount: e.target.value })} required /></Field>
          <Field label="Maximum amount (₹)" required><Input type="number" min={1} value={p.max_amount} onChange={(e) => setP({ ...p, max_amount: e.target.value })} required /></Field>
          <Field label="Interest rate (% p.a.)" required><Input type="number" step="0.01" min={0} max={40} value={p.interest_rate} onChange={(e) => setP({ ...p, interest_rate: e.target.value })} required /></Field>
          <Field label="Max tenure (months)" required><Input type="number" min={6} max={360} value={p.max_tenure_months} onChange={(e) => setP({ ...p, max_tenure_months: e.target.value })} required /></Field>
          <Field label="Moratorium (months)"><Input type="number" min={0} max={120} value={p.moratorium_months} onChange={(e) => setP({ ...p, moratorium_months: e.target.value })} /></Field>
          <Field label="Collateral above (₹)" hint="Empty = never required"><Input type="number" min={0} value={p.collateral_threshold} onChange={(e) => setP({ ...p, collateral_threshold: e.target.value })} /></Field>
        </div>
        <Field label="Study location">
          <NativeSelect value={p.study_location} onChange={(e) => setP({ ...p, study_location: e.target.value })}>
            <option value="domestic">Domestic</option><option value="abroad">Abroad</option><option value="any">Any</option>
          </NativeSelect>
        </Field>
        <Checkbox label="Active (offered to students)" checked={p.is_active} onChange={(v) => setP({ ...p, is_active: v })} />
      </FormDialog>

      <FormDialog open={!!iEdit} onOpenChange={(o) => !o && setIEdit(null)} title={iEdit === "new" ? "New institution" : "Edit institution"} onSubmit={saveInst}>
        <Field label="Name" required><Input value={inst.name} onChange={(e) => setInst({ ...inst, name: e.target.value })} required /></Field>
        <Field label="Affiliated university"><Input value={inst.university} onChange={(e) => setInst({ ...inst, university: e.target.value })} /></Field>
        <div className="grid gap-3 sm:grid-cols-2">
          <Field label="City"><Input value={inst.city} onChange={(e) => setInst({ ...inst, city: e.target.value })} /></Field>
          <Field label="Country"><Input value={inst.country} onChange={(e) => setInst({ ...inst, country: e.target.value })} /></Field>
        </div>
        <Field label="Category">
          <NativeSelect value={inst.category} onChange={(e) => setInst({ ...inst, category: e.target.value })}>
            <option value="premier">Premier</option><option value="standard">Standard</option><option value="unlisted">Unlisted</option>
          </NativeSelect>
        </Field>
        <Checkbox label="Recognised by the bank" checked={inst.is_recognized} onChange={(v) => setInst({ ...inst, is_recognized: v })} />
      </FormDialog>

      <FormDialog open={!!courseFor} onOpenChange={(o) => !o && setCourseFor(null)} title={`Add course to ${courseFor?.name ?? ""}`} onSubmit={saveCourse}>
        <Field label="Course name" required><Input value={course.name} onChange={(e) => setCourse({ ...course, name: e.target.value })} required /></Field>
        <div className="grid gap-3 sm:grid-cols-2">
          <Field label="Level">
            <NativeSelect value={course.level} onChange={(e) => setCourse({ ...course, level: e.target.value })}>
              <option value="undergraduate">Undergraduate</option><option value="postgraduate">Postgraduate</option><option value="doctoral">Doctoral</option><option value="diploma">Diploma</option>
            </NativeSelect>
          </Field>
          <Field label="Duration (months)"><Input type="number" min={1} max={120} value={course.duration_months} onChange={(e) => setCourse({ ...course, duration_months: e.target.value })} /></Field>
        </div>
        <Checkbox label="Professional course" checked={course.is_professional} onChange={(v) => setCourse({ ...course, is_professional: v })} />
      </FormDialog>
    </>
  );
}
