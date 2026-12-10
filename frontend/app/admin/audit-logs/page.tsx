"use client";
import { Fragment, useState } from "react";
import { ChevronDown, ChevronRight, Search } from "lucide-react";
import { Card } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Input, NativeSelect } from "@/components/ui/input";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { EmptyState, LoadingBlock, PageHeader, Pagination } from "@/components/common";
import { useApi } from "@/hooks/use-api";
import { qs } from "@/lib/api";
import { datetime, titleCase } from "@/lib/utils";
import type { Paged } from "@/types";

interface AuditRow {
  id: string; actor_id: string | null; actor_role: string | null; action: string; entity_type: string; entity_id: string | null;
  details: Record<string, unknown> | null; ip_address: string | null; created_at: string; actor_name: string;
}

const ENTITY_TYPES = ["application", "document", "extracted_field", "validation_result", "risk_flag", "user", "student", "loan_manager", "loan_product", "loan_requirement", "validation_rule", "institution", "course"];

export default function AuditLogsPage() {
  const [action, setAction] = useState("");
  const [entityType, setEntityType] = useState("");
  const [entityId, setEntityId] = useState("");
  const [filters, setFilters] = useState({ action: "", entity_type: "", entity_id: "" });
  const [page, setPage] = useState(1);
  const [open, setOpen] = useState<string | null>(null);
  const { data, loading } = useApi<Paged<AuditRow>>(`/admin/audit-logs${qs({ ...filters, page, page_size: 50 })}`);

  return (
    <>
      <PageHeader title="Audit logs" description="Append-only record of sign-ins, document access, verification actions, QC runs, decisions and configuration changes." />
      <Card>
        <form className="flex flex-wrap gap-2 border-b p-4" onSubmit={(e) => { e.preventDefault(); setFilters({ action, entity_type: entityType, entity_id: entityId.trim() }); setPage(1); }}>
          <div className="relative min-w-52 flex-1">
            <Search className="absolute left-3 top-1/2 size-4 -translate-y-1/2 text-muted-foreground" />
            <Input className="pl-9" placeholder="Action prefix, e.g. document. or auth.login" value={action} onChange={(e) => setAction(e.target.value)} />
          </div>
          <NativeSelect className="w-52" value={entityType} onChange={(e) => setEntityType(e.target.value)} aria-label="Entity type">
            <option value="">All entities</option>
            {ENTITY_TYPES.map((t) => <option key={t} value={t}>{titleCase(t)}</option>)}
          </NativeSelect>
          <Input className="w-72" placeholder="Entity ID" value={entityId} onChange={(e) => setEntityId(e.target.value)} />
          <Button type="submit" variant="outline">Filter</Button>
        </form>
        {loading && !data ? <div className="p-4"><LoadingBlock rows={8} /></div> : !data?.items.length ? <EmptyState title="No audit entries match" /> : (
          <>
            <Table>
              <TableHeader><TableRow><TableHead className="w-8" /><TableHead>Time</TableHead><TableHead>Actor</TableHead><TableHead>Action</TableHead><TableHead>Entity</TableHead><TableHead>IP</TableHead></TableRow></TableHeader>
              <TableBody>
                {data.items.map((r) => (
                  <Fragment key={r.id}>
                    <TableRow className="cursor-pointer" onClick={() => setOpen(open === r.id ? null : r.id)}>
                      <TableCell>{open === r.id ? <ChevronDown className="size-4" /> : <ChevronRight className="size-4" />}</TableCell>
                      <TableCell className="whitespace-nowrap text-sm">{datetime(r.created_at)}</TableCell>
                      <TableCell><div className="text-sm">{r.actor_name}</div>{r.actor_role && <div className="text-xs text-muted-foreground">{titleCase(r.actor_role)}</div>}</TableCell>
                      <TableCell><Badge variant="outline" className="font-mono">{r.action}</Badge></TableCell>
                      <TableCell className="text-sm">{titleCase(r.entity_type)}{r.entity_id && <div className="font-mono text-[11px] text-muted-foreground">{r.entity_id}</div>}</TableCell>
                      <TableCell className="text-xs text-muted-foreground">{r.ip_address ?? "—"}</TableCell>
                    </TableRow>
                    {open === r.id && (
                      <TableRow>
                        <TableCell />
                        <TableCell colSpan={5}><pre className="max-h-64 overflow-auto whitespace-pre-wrap rounded-md bg-muted p-3 text-xs">{JSON.stringify(r.details ?? {}, null, 2)}</pre></TableCell>
                      </TableRow>
                    )}
                  </Fragment>
                ))}
              </TableBody>
            </Table>
            <Pagination page={page} pageSize={50} total={data.total} onPage={setPage} />
          </>
        )}
      </Card>
    </>
  );
}
