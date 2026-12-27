"use client";
import Link from "next/link";
import { FilePlus2 } from "lucide-react";
import { Card } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { EmptyState, LoadingBlock, PageHeader } from "@/components/common";
import { AppStatusBadge } from "@/components/status";
import { useApi } from "@/hooks/use-api";
import { date, money } from "@/lib/utils";
import type { ApplicationSummary, Paged } from "@/types";

export default function MyApplications() {
  const { data, loading } = useApi<Paged<ApplicationSummary>>("/applications?page_size=100");
  return (
    <>
      <PageHeader title="My applications" description="Application status tracking" actions={<Button asChild><Link href="/student/applications/new"><FilePlus2 /> New application</Link></Button>} />
      <Card>
        {loading && !data ? <LoadingBlock /> : !data?.items.length ? <EmptyState title="No applications yet" /> : (
          <Table>
            <TableHeader><TableRow><TableHead>Reference</TableHead><TableHead>Course</TableHead><TableHead>Amount</TableHead><TableHead>Status</TableHead><TableHead>Updated</TableHead><TableHead /></TableRow></TableHeader>
            <TableBody>
              {data.items.map((a) => (
                <TableRow key={a.id}>
                  <TableCell className="font-medium whitespace-nowrap">{a.reference_no}</TableCell>
                  <TableCell><div className="max-w-[280px] truncate">{a.course_name || "—"}</div><div className="text-xs text-muted-foreground">{a.institution_name}</div></TableCell>
                  <TableCell className="tabular">{money(a.requested_amount)}</TableCell>
                  <TableCell><AppStatusBadge status={a.status} /></TableCell>
                  <TableCell className="text-muted-foreground">{date(a.updated_at)}</TableCell>
                  <TableCell className="text-right">
                    <Button size="sm" variant="outline" asChild>
                      <Link href={a.status === "DRAFT" ? `/student/applications/${a.id}/edit` : `/student/applications/${a.id}`}>{a.status === "DRAFT" ? "Continue" : "View"}</Link>
                    </Button>
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        )}
      </Card>
    </>
  );
}
