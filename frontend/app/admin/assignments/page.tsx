"use client";
import Link from "next/link";
import { useState } from "react";
import { ArrowRightLeft, UserPlus } from "lucide-react";
import { toast } from "sonner";
import { Card, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input, NativeSelect } from "@/components/ui/input";
import { Field } from "@/components/ui/label";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { EmptyState, LoadingBlock, PageHeader } from "@/components/common";
import { AppStatusBadge } from "@/components/status";
import { FormDialog, Checkbox } from "@/components/admin/form-dialog";
import { useApi } from "@/hooks/use-api";
import { api, qs } from "@/lib/api";
import { datetime, money } from "@/lib/utils";
import type { ApplicationSummary, ManagerRow, Paged } from "@/types";

interface AssignmentRow {
  id: string; application_id: string; manager_id: string; assigned_at: string; unassigned_at: string | null; is_active: boolean; note: string | null;
  manager_name: string; reference_no: string; application_status: string; applicant_name: string | null;
}

export default function AssignmentsPage() {
  const [showHistory, setShowHistory] = useState(false);
  const assignments = useApi<AssignmentRow[]>(`/admin/assignments${qs({ active_only: !showHistory })}`);
  const unassigned = useApi<Paged<ApplicationSummary>>("/applications?assigned=unassigned&page_size=50");
  const managers = useApi<ManagerRow[]>("/admin/managers");
  const [target, setTarget] = useState<{ application_id: string; reference_no: string; current?: string } | null>(null);
  const [managerId, setManagerId] = useState("");
  const [note, setNote] = useState("");

  function open(t: { application_id: string; reference_no: string; current?: string }) {
    setTarget(t);
    setNote("");
    const first = managers.data?.find((m) => m.is_active && m.is_available && m.id !== t.current);
    setManagerId(first?.id ?? "");
  }
  async function assign() {
    if (!managerId) throw new Error("Choose a loan manager");
    await api.post(`/applications/${target!.application_id}/assign`, { manager_id: managerId, note: note || null });
    toast.success(`${target!.reference_no} assigned`);
    assignments.reload();
    unassigned.reload();
    managers.reload();
  }

  return (
    <>
      <PageHeader title="Application assignments" description="Assign unallocated applications and rebalance work between loan managers." />
      <Card className="mb-6">
        <CardHeader>
          <CardTitle className="text-base">Waiting for assignment</CardTitle>
          <CardDescription>Submitted applications with no active loan manager (for example when every manager was at capacity).</CardDescription>
        </CardHeader>
        {unassigned.loading && !unassigned.data ? <div className="p-4"><LoadingBlock rows={2} /></div> : !unassigned.data?.items.length ? <EmptyState title="Every submitted application has an owner" /> : (
          <Table>
            <TableHeader><TableRow><TableHead>Reference</TableHead><TableHead>Applicant</TableHead><TableHead>Status</TableHead><TableHead>Amount</TableHead><TableHead>Submitted</TableHead><TableHead /></TableRow></TableHeader>
            <TableBody>
              {unassigned.data.items.map((a) => (
                <TableRow key={a.id}>
                  <TableCell className="font-medium whitespace-nowrap"><Link className="hover:underline" href={`/admin/applications/${a.id}`}>{a.reference_no}</Link></TableCell>
                  <TableCell>{a.applicant_name ?? "—"}</TableCell>
                  <TableCell><AppStatusBadge status={a.status} /></TableCell>
                  <TableCell>{money(a.requested_amount)}</TableCell>
                  <TableCell className="text-sm">{datetime(a.submitted_at)}</TableCell>
                  <TableCell className="text-right"><Button size="sm" onClick={() => open({ application_id: a.id, reference_no: a.reference_no })}><UserPlus /> Assign</Button></TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        )}
      </Card>

      <Card>
        <CardHeader className="flex-row items-center justify-between space-y-0">
          <div>
            <CardTitle className="text-base">{showHistory ? "All assignments" : "Active assignments"}</CardTitle>
            <CardDescription>Reassigning ends the current assignment and notifies the new manager.</CardDescription>
          </div>
          <Checkbox label="Include ended assignments" checked={showHistory} onChange={setShowHistory} />
        </CardHeader>
        {assignments.loading && !assignments.data ? <div className="p-4"><LoadingBlock /></div> : !assignments.data?.length ? <EmptyState title="No assignments" /> : (
          <Table>
            <TableHeader><TableRow><TableHead>Reference</TableHead><TableHead>Applicant</TableHead><TableHead>Status</TableHead><TableHead>Manager</TableHead><TableHead>Assigned</TableHead><TableHead>Note</TableHead><TableHead /></TableRow></TableHeader>
            <TableBody>
              {assignments.data.map((r) => (
                <TableRow key={r.id} className={r.is_active ? undefined : "opacity-60"}>
                  <TableCell className="font-medium whitespace-nowrap"><Link className="hover:underline" href={`/admin/applications/${r.application_id}`}>{r.reference_no}</Link></TableCell>
                  <TableCell>{r.applicant_name ?? "—"}</TableCell>
                  <TableCell><AppStatusBadge status={r.application_status} /></TableCell>
                  <TableCell>{r.manager_name}</TableCell>
                  <TableCell className="text-sm">{datetime(r.assigned_at)}{r.unassigned_at && <div className="text-xs text-muted-foreground">ended {datetime(r.unassigned_at)}</div>}</TableCell>
                  <TableCell className="max-w-48 truncate text-sm" title={r.note ?? ""}>{r.note ?? "—"}</TableCell>
                  <TableCell className="text-right">
                    {r.is_active && !["SANCTIONED", "REJECTED", "WITHDRAWN"].includes(r.application_status) && (
                      <Button size="sm" variant="outline" onClick={() => open({ application_id: r.application_id, reference_no: r.reference_no, current: r.manager_id })}><ArrowRightLeft /> Reassign</Button>
                    )}
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        )}
      </Card>

      <FormDialog open={!!target} onOpenChange={(o) => !o && setTarget(null)} title={`Assign ${target?.reference_no ?? ""}`} submitLabel="Assign" onSubmit={assign}>
        <Field label="Loan manager" required>
          <NativeSelect value={managerId} onChange={(e) => setManagerId(e.target.value)}>
            <option value="">Select a manager</option>
            {(managers.data ?? []).filter((m) => m.is_active).map((m) => (
              <option key={m.id} value={m.id} disabled={m.id === target?.current || m.active_assignments >= m.max_active_assignments}>
                {m.full_name} ({m.employee_code}) · {m.active_assignments}/{m.max_active_assignments}{m.is_available ? "" : " · unavailable"}{m.id === target?.current ? " · current" : ""}
              </option>
            ))}
          </NativeSelect>
        </Field>
        <Field label="Note"><Input value={note} onChange={(e) => setNote(e.target.value)} placeholder="Optional, e.g. rebalancing workload" maxLength={500} /></Field>
      </FormDialog>
    </>
  );
}
