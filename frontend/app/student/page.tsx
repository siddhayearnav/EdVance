"use client";
import Link from "next/link";
import { ArrowRight, Bell, CheckCircle2, FilePlus2, FileText, AlertTriangle } from "lucide-react";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Alert } from "@/components/ui/misc";
import { EmptyState, LoadingBlock, PageHeader, StatCard } from "@/components/common";
import { AppStatusBadge } from "@/components/status";
import { useApi } from "@/hooks/use-api";
import { useAuth } from "@/lib/auth";
import { date, datetime, money } from "@/lib/utils";
import type { ApplicationSummary, Notification, Paged } from "@/types";

export default function StudentOverview() {
  const { user } = useAuth();
  const apps = useApi<Paged<ApplicationSummary>>("/applications?page_size=50");
  const notes = useApi<{ items: Notification[]; unread: number }>("/notifications?limit=5");
  const items = apps.data?.items || [];
  const actionNeeded = items.filter((a) => a.status === "INCOMPLETE");
  const drafts = items.filter((a) => a.status === "DRAFT");

  return (
    <>
      <PageHeader title={`Welcome, ${user?.full_name.split(" ")[0]}`} description="Track your education loan applications and complete any pending steps."
        actions={<Button asChild><Link href="/student/applications/new"><FilePlus2 /> New application</Link></Button>} />
      {actionNeeded.map((a) => (
        <Alert key={a.id} variant="warning" title={`Action required on ${a.reference_no}`} className="mb-4">
          Some documents or information need your attention. <Link className="font-medium underline" href={`/student/applications/${a.id}`}>Review and fix</Link>
        </Alert>
      ))}
      <div className="mb-6 grid gap-4 sm:grid-cols-3">
        <StatCard label="Applications" value={items.length} icon={FileText} />
        <StatCard label="Drafts in progress" value={drafts.length} icon={FilePlus2} tone="info" />
        <StatCard label="Needs your action" value={actionNeeded.length} icon={AlertTriangle} tone={actionNeeded.length ? "warning" : "success"} />
      </div>
      <div className="grid gap-6 lg:grid-cols-[2fr_1fr]">
        <Card>
          <CardHeader><CardTitle>Your applications</CardTitle><CardDescription>Open an application to continue or view its status.</CardDescription></CardHeader>
          <CardContent className="p-0">
            {apps.loading && !apps.data ? <LoadingBlock /> : !items.length ? (
              <EmptyState title="No applications yet" description="Start a new education loan application. You can save it as a draft and continue later."
                action={<Button asChild><Link href="/student/applications/new">Start application</Link></Button>} />
            ) : (
              <ul className="divide-y">
                {items.map((a) => (
                  <li key={a.id}>
                    <Link href={a.status === "DRAFT" ? `/student/applications/${a.id}/edit` : `/student/applications/${a.id}`} className="flex items-center gap-4 px-5 py-4 hover:bg-muted/40">
                      <div className="min-w-0 flex-1">
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="font-medium">{a.reference_no}</span>
                          <AppStatusBadge status={a.status} />
                        </div>
                        <p className="mt-0.5 truncate text-sm text-muted-foreground">{a.course_name || "Course not entered"} · {a.institution_name || "Institution not entered"}</p>
                        <p className="text-xs text-muted-foreground">{a.status === "DRAFT" ? `Draft · step ${a.current_step} of 7 · updated ${date(a.updated_at)}` : `Submitted ${date(a.submitted_at)}`}</p>
                      </div>
                      <div className="hidden text-right sm:block">
                        <p className="text-sm font-medium tabular">{money(a.requested_amount)}</p>
                        <p className="text-xs text-muted-foreground">{a.document_count} documents</p>
                      </div>
                      <ArrowRight className="size-4 text-muted-foreground" />
                    </Link>
                  </li>
                ))}
              </ul>
            )}
          </CardContent>
        </Card>
        <Card>
          <CardHeader className="flex-row items-center justify-between"><CardTitle>Recent notifications</CardTitle><Link href="/student/notifications" className="text-sm text-primary hover:underline">View all</Link></CardHeader>
          <CardContent>
            {!notes.data?.items.length ? <p className="text-sm text-muted-foreground">No notifications yet.</p> : (
              <ul className="space-y-3">
                {notes.data.items.map((n) => (
                  <li key={n.id} className="flex gap-2.5 text-sm">
                    {n.category === "success" ? <CheckCircle2 className="mt-0.5 size-4 text-emerald-600" /> : <Bell className="mt-0.5 size-4 text-muted-foreground" />}
                    <div><p className="font-medium leading-snug">{n.title}</p><p className="text-xs text-muted-foreground">{datetime(n.created_at)}</p></div>
                  </li>
                ))}
              </ul>
            )}
          </CardContent>
        </Card>
      </div>
    </>
  );
}
