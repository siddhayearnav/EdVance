"use client";
import Link from "next/link";
import { useState } from "react";
import { Search, UserPlus } from "lucide-react";
import { toast } from "sonner";
import { Card } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input, NativeSelect } from "@/components/ui/input";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { EmptyState, LoadingBlock, Pagination } from "@/components/common";
import { APP_STATUS_OPTIONS, AppStatusBadge, QCBadge } from "@/components/status";
import { useApi } from "@/hooks/use-api";
import { api, errorMessage, qs } from "@/lib/api";
import { applicationsHref, useAuth } from "@/lib/auth";
import { date, money } from "@/lib/utils";
import type { ApplicationSummary, Paged } from "@/types";

export function ApplicationsTable({ fixedStatus, fixedAssigned, showFilters = true, linkSuffix = "", emptyText = "No applications match these filters." }: {
  fixedStatus?: string; fixedAssigned?: "me" | "unassigned" | "any"; showFilters?: boolean; linkSuffix?: string; emptyText?: string;
}) {
  const { user } = useAuth();
  const [q, setQ] = useState("");
  const [query, setQuery] = useState("");
  const [status, setStatus] = useState("");
  const [qc, setQc] = useState("");
  const [assigned, setAssigned] = useState<string>(fixedAssigned || "any");
  const [page, setPage] = useState(1);
  const path = `/applications${qs({ q: query, status: fixedStatus || status, qc_status: qc, assigned: fixedAssigned || assigned, page, page_size: 20 })}`;
  const { data, loading, reload } = useApi<Paged<ApplicationSummary>>(path);

  async function claim(a: ApplicationSummary) {
    try {
      await api.post(`/applications/${a.id}/assign`, {});
      toast.success(`${a.reference_no} assigned to you`);
      reload();
    } catch (e) {
      toast.error(errorMessage(e));
    }
  }

  return (
    <Card>
      {showFilters && (
        <form className="flex flex-col gap-3 border-b p-4 md:flex-row md:items-center" onSubmit={(e) => { e.preventDefault(); setPage(1); setQuery(q); }}>
          <div className="relative flex-1">
            <Search className="absolute left-3 top-2.5 size-4 text-muted-foreground" />
            <Input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search reference, applicant, institution or course" className="pl-9" />
          </div>
          {!fixedStatus && (
            <NativeSelect value={status} onChange={(e) => { setStatus(e.target.value); setPage(1); }} className="md:w-48">
              <option value="">All statuses</option>
              {APP_STATUS_OPTIONS.filter((o) => o.value !== "DRAFT").map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
            </NativeSelect>
          )}
          <NativeSelect value={qc} onChange={(e) => { setQc(e.target.value); setPage(1); }} className="md:w-40">
            <option value="">All QC results</option>
            <option value="PASS">PASS</option><option value="REVIEW">REVIEW</option><option value="INCOMPLETE">INCOMPLETE</option><option value="PROCESSING">Processing</option>
          </NativeSelect>
          {!fixedAssigned && (
            <NativeSelect value={assigned} onChange={(e) => { setAssigned(e.target.value); setPage(1); }} className="md:w-44">
              <option value="any">Any assignee</option>
              {user?.role === "loan_manager" && <option value="me">Assigned to me</option>}
              <option value="unassigned">Unassigned</option>
            </NativeSelect>
          )}
          <Button type="submit" variant="secondary">Search</Button>
        </form>
      )}
      {loading && !data ? <LoadingBlock /> : !data?.items.length ? <EmptyState title="Nothing here" description={emptyText} /> : (
        <>
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Reference</TableHead><TableHead>Applicant</TableHead><TableHead>Course</TableHead><TableHead className="text-right">Amount</TableHead>
                <TableHead>QC</TableHead><TableHead>Status</TableHead><TableHead>Assigned</TableHead><TableHead>Submitted</TableHead><TableHead />
              </TableRow>
            </TableHeader>
            <TableBody>
              {data.items.map((a) => (
                <TableRow key={a.id}>
                  <TableCell className="font-medium whitespace-nowrap"><Link className="hover:underline" href={`${applicationsHref(user?.role)}/${a.id}${linkSuffix}`}>{a.reference_no}</Link></TableCell>
                  <TableCell>{a.applicant_name}</TableCell>
                  <TableCell><div className="max-w-[240px] truncate">{a.course_name}</div><div className="max-w-[240px] truncate text-xs text-muted-foreground">{a.institution_name}</div></TableCell>
                  <TableCell className="text-right tabular">{money(a.requested_amount)}</TableCell>
                  <TableCell><QCBadge status={a.qc_status} /></TableCell>
                  <TableCell><AppStatusBadge status={a.status} /></TableCell>
                  <TableCell className="text-sm">{a.assigned_manager?.name.split(" (")[0] || <span className="text-muted-foreground">Unassigned</span>}</TableCell>
                  <TableCell className="text-muted-foreground">{date(a.submitted_at)}</TableCell>
                  <TableCell className="text-right">
                    <div className="flex justify-end gap-1">
                      {user?.role === "loan_manager" && !a.assigned_manager && !["SANCTIONED", "REJECTED", "WITHDRAWN"].includes(a.status) && (
                        <Button size="sm" variant="outline" onClick={() => claim(a)}><UserPlus /> Assign to me</Button>
                      )}
                      <Button size="sm" variant="ghost" asChild><Link href={`${applicationsHref(user?.role)}/${a.id}${linkSuffix}`}>Open</Link></Button>
                    </div>
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
          <Pagination page={page} pageSize={20} total={data.total} onPage={setPage} />
        </>
      )}
    </Card>
  );
}
