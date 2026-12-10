"use client";
import { useState } from "react";
import { Pencil } from "lucide-react";
import { toast } from "sonner";
import { Card } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Input } from "@/components/ui/input";
import { Field } from "@/components/ui/label";
import { Progress } from "@/components/ui/misc";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { EmptyState, LoadingBlock, PageHeader } from "@/components/common";
import { Checkbox, FormDialog } from "@/components/admin/form-dialog";
import { useApi } from "@/hooks/use-api";
import { api } from "@/lib/api";
import type { ManagerRow } from "@/types";


export default function ManagersPage() {
  const { data, loading, reload } = useApi<ManagerRow[]>("/admin/managers");
  const [edit, setEdit] = useState<ManagerRow | null>(null);
  const [form, setForm] = useState({ branch: "", max_active_assignments: 25, can_record_decisions: false, is_available: true });

  function openEdit(m: ManagerRow) {
    setForm({ branch: m.branch ?? "", max_active_assignments: m.max_active_assignments, can_record_decisions: m.can_record_decisions, is_available: m.is_available });
    setEdit(m);
  }
  async function save() {
    await api.patch(`/admin/managers/${edit!.id}`, { ...form, branch: form.branch || null });
    toast.success("Loan manager updated");
    reload();
  }

  return (
    <>
      <PageHeader title="Loan managers" description="Capacity, availability and decision authority. New applications are auto-assigned to the least-loaded available manager." />
      <Card>
        {loading && !data ? <div className="p-4"><LoadingBlock /></div> : !data?.length ? <EmptyState title="No loan managers" description="Create one from the Users page." /> : (
          <Table>
            <TableHeader><TableRow><TableHead>Manager</TableHead><TableHead>Branch</TableHead><TableHead className="w-56">Workload</TableHead><TableHead>Availability</TableHead><TableHead>Decision authority</TableHead><TableHead className="w-10" /></TableRow></TableHeader>
            <TableBody>
              {data.map((m) => (
                <TableRow key={m.id}>
                  <TableCell><div className="font-medium">{m.full_name}</div><div className="text-xs text-muted-foreground">{m.employee_code} · {m.email}</div></TableCell>
                  <TableCell className="text-sm">{m.branch ?? "—"}</TableCell>
                  <TableCell>
                    <div className="mb-1 text-xs text-muted-foreground">{m.active_assignments} of {m.max_active_assignments} active</div>
                    <Progress value={Math.min(100, (m.active_assignments / m.max_active_assignments) * 100)} />
                  </TableCell>
                  <TableCell>{!m.is_active ? <Badge variant="danger">Account deactivated</Badge> : m.is_available ? <Badge variant="success">Available</Badge> : <Badge variant="warning">Unavailable</Badge>}</TableCell>
                  <TableCell>{m.can_record_decisions ? <Badge variant="info">Authorised</Badge> : <Badge variant="neutral">Review only</Badge>}</TableCell>
                  <TableCell><Button variant="ghost" size="icon" aria-label={`Edit ${m.full_name}`} onClick={() => openEdit(m)}><Pencil /></Button></TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        )}
      </Card>
      <FormDialog open={!!edit} onOpenChange={(o) => !o && setEdit(null)} title={`Edit ${edit?.full_name ?? ""}`} onSubmit={save}>
        <Field label="Branch"><Input value={form.branch} onChange={(e) => setForm({ ...form, branch: e.target.value })} /></Field>
        <Field label="Maximum active assignments"><Input type="number" min={1} max={500} value={form.max_active_assignments} onChange={(e) => setForm({ ...form, max_active_assignments: Number(e.target.value) })} /></Field>
        <Checkbox label="Available for new assignments" checked={form.is_available} onChange={(v) => setForm({ ...form, is_available: v })} />
        <Checkbox label="Authorised to record final lending decisions" hint="Sanction and rejection are recorded only by authorised personnel, never by the system." checked={form.can_record_decisions} onChange={(v) => setForm({ ...form, can_record_decisions: v })} />
      </FormDialog>
    </>
  );
}
