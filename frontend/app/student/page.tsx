"use client";
import Link from "next/link";
import { AlertTriangle, ArrowRight, Bell, CalendarDays, CheckCircle2, FilePlus2, FileText, Hourglass } from "lucide-react";
import { Card } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Alert, Progress } from "@/components/ui/misc";
import { EmptyState, LoadingBlock, PageHeader, StatCard } from "@/components/common";
import { StepsIllustration } from "@/components/steps-illustration";
import { LoanSummary } from "@/components/student/loan-panel";
import { AppStatusBadge } from "@/components/status";
import { useApi } from "@/hooks/use-api";
import { useAuth } from "@/lib/auth";
import { date, datetime, money } from "@/lib/utils";
import type { ApplicationSummary, Notification, Paged } from "@/types";

/** Where an application sits on the path from draft to sanction (stage out of 5). */
const STAGE: Record<string, number> = {
  DRAFT: 1, SUBMITTED: 2, PROCESSING: 2, INCOMPLETE: 2, MANUAL_REVIEW: 3, QC_CLEARED: 3, ELIGIBILITY_ASSESSED: 4, SANCTIONED: 5,
};
const STAGE_COUNT = 5;

function nextStep(a: ApplicationSummary | undefined): { title: string; text: string; href: string; cta: string; done?: boolean } {
  if (!a) return { title: "Start your application", text: "It takes a few minutes and you can save a draft at any point.", href: "/student/applications/new", cta: "New application" };
  const view = `/student/applications/${a.id}`;
  switch (a.status) {
    case "DRAFT": return { title: `Finish step ${a.current_step} of 7`, text: `Draft updated ${date(a.updated_at)}.`, href: `${view}/edit`, cta: "Continue application" };
    case "INCOMPLETE": return { title: "Your action is needed", text: "Some documents or details need attention before review can continue.", href: view, cta: "Review and fix" };
    case "SANCTIONED": return { title: "Loan sanctioned", text: "See your payouts and repayment plan.", href: view, cta: "View loan", done: true };
    case "REJECTED": case "WITHDRAWN": return { title: "Application closed", text: "You can start a new application at any time.", href: "/student/applications/new", cta: "New application", done: true };
    default: return { title: "Nothing to do right now", text: "We'll notify you as soon as your application moves forward.", href: view, cta: "View application", done: true };
  }
}

export default function StudentOverview() {
  const { user } = useAuth();
  const apps = useApi<Paged<ApplicationSummary>>("/applications?page_size=50");
  const notes = useApi<{ items: Notification[]; unread: number }>("/notifications?limit=5");
  const items = apps.data?.items || [];
  const actionNeeded = items.filter((a) => a.status === "INCOMPLETE");
  const drafts = items.filter((a) => a.status === "DRAFT");
  const inReview = items.filter((a) => ["SUBMITTED", "PROCESSING", "MANUAL_REVIEW", "QC_CLEARED", "ELIGIBILITY_ASSESSED"].includes(a.status));
  const latest = [...items].sort((a, b) => (b.updated_at || "").localeCompare(a.updated_at || ""))[0];
  const loan = items.filter((a) => a.status === "SANCTIONED").sort((a, b) => (b.updated_at || "").localeCompare(a.updated_at || ""))[0];
  const stage = latest ? STAGE[latest.status] ?? 0 : 0;
  const percent = Math.round((stage / STAGE_COUNT) * 100);
  const step = nextStep(latest);
  const firstName = user?.full_name.split(" ")[0];

  return (
    <div className="space-y-5">
      <PageHeader eyebrow="My loan dashboard" title={`Welcome back, ${firstName}.`} description="Here's what's happening with your education loan applications."
        actions={<span className="inline-flex min-h-10 items-center gap-2 rounded-lg border border-line bg-panel px-3 text-sm font-bold text-muted-foreground"><CalendarDays className="size-4" />{date(new Date().toISOString())}</span>} />

      {actionNeeded.map((a) => (
        <Alert key={a.id} variant="warning" title={`Action required on ${a.reference_no}`}>
          Some documents or information need your attention. <Link className="font-bold underline" href={`/student/applications/${a.id}`}>Review and fix</Link>
        </Alert>
      ))}

      <section className="relative isolate overflow-hidden rounded-[17px] border border-line bg-linear-to-r from-rail to-raised">
        <StepsIllustration className="pointer-events-none absolute -bottom-4 right-0 hidden h-[242px] w-[46%] sm:block xl:right-5 xl:h-[255px]" />
        <div className="relative w-full p-5 sm:w-[61%] sm:px-7 sm:py-6">
          <p className="inline-flex items-center gap-2 rounded-full bg-raised px-2.5 py-1 text-xs font-bold uppercase tracking-[.09em] text-brass">
            <span className="size-1.5 rounded-full bg-brass" /> {latest?.status === "SANCTIONED" ? "Loan sanctioned" : "Your application journey"}
          </p>
          <h2 className="mt-3 font-display text-[25px] leading-tight font-extrabold tracking-[-.045em] sm:text-[29px]">
            {!latest ? "Take the first step toward your education loan." : latest.status === "SANCTIONED" ? "Your loan has been sanctioned." : "One step closer to your education loan."}
          </h2>
          <p className="mt-2 text-sm text-muted-foreground">
            {latest ? <>Your latest application <strong className="text-foreground">{latest.reference_no}</strong> is at stage <strong className="text-foreground">{stage} of {STAGE_COUNT}</strong>.</> : "Start an application and track every step here."}
          </p>
          <Progress value={percent} className="mt-4 max-w-[250px]" />
          <Link href={latest ? `/student/applications/${latest.id}` : "/student/applications/new"} className="mt-2 inline-flex min-h-11 items-center gap-2 text-sm font-bold text-brass hover:underline">
            {latest ? "View application details" : "Start application"} <ArrowRight className="size-4" />
          </Link>
        </div>
      </section>

      {loan && <LoanSummary applicationId={loan.id} />}

      <div className="grid gap-3 sm:grid-cols-3 lg:gap-4">
        <StatCard label="Applications" value={items.length} hint={`${inReview.length} under review`} icon={FileText} />
        <StatCard label="Drafts in progress" value={drafts.length} hint={drafts.length ? "Continue where you left off" : "No drafts saved"} icon={FilePlus2} tone="success" />
        <StatCard label="Needs your action" value={actionNeeded.length} hint={actionNeeded.length ? "Documents or details to fix" : "You're all caught up"} icon={AlertTriangle} tone="warning" />
      </div>

      <div className="grid items-stretch gap-4 min-[1100px]:grid-cols-[minmax(0,1.88fr)_minmax(290px,1fr)]">
        <Card className="min-w-0">
          <div className="flex flex-wrap items-center justify-between gap-2 px-5 py-3 sm:px-6">
            <div><h2 className="font-display text-lg font-extrabold tracking-[-.035em]">Your applications</h2><p className="mt-1 text-sm text-muted-foreground">Open an application to continue or view its status.</p></div>
            <Button variant="ghost" className="px-2 text-brass" asChild><Link href="/student/applications">View all <ArrowRight /></Link></Button>
          </div>
          <div className="border-t border-line">
            {apps.loading && !apps.data ? <LoadingBlock /> : !items.length ? (
              <EmptyState title="No applications yet" description="Start a new education loan application. You can save it as a draft and continue later."
                action={<Button asChild><Link href="/student/applications/new">Start application <ArrowRight /></Link></Button>} />
            ) : (
              <ul className="divide-y divide-line">
                {items.slice(0, 6).map((a) => (
                  <li key={a.id}>
                    <Link href={a.status === "DRAFT" ? `/student/applications/${a.id}/edit` : `/student/applications/${a.id}`} className="flex items-center gap-3 px-5 py-3 text-sm hover:bg-raised/50 sm:px-6">
                      <span className="grid size-9 shrink-0 place-items-center rounded-lg bg-raised text-muted-foreground"><FileText className="size-[17px]" /></span>
                      <div className="min-w-0 flex-1">
                        <p className="font-bold">{a.reference_no}</p>
                        <p className="truncate text-muted-foreground">{a.course_name || "Course not entered"} · {a.institution_name || "Institution not entered"}</p>
                      </div>
                      <AppStatusBadge status={a.status} />
                      <strong className="ml-1 hidden tabular sm:ml-5 sm:block">{money(a.requested_amount)}</strong>
                    </Link>
                  </li>
                ))}
              </ul>
            )}
          </div>
        </Card>

        <Card className="flex min-w-0 flex-col p-5 sm:p-6">
          <div className="flex items-center justify-between gap-2">
            <h2 className="font-display text-lg font-extrabold tracking-[-.035em]">Next step</h2>
            <span className={`shrink-0 rounded-full px-2.5 py-1 text-xs font-bold ${step.done ? "bg-success-well text-success" : "bg-warning-well text-warning"}`}>{step.done ? "Up to date" : "To do"}</span>
          </div>
          <div className="mt-5 flex items-center gap-3">
            <span className="grid size-11 shrink-0 place-items-center rounded-xl bg-raised text-brass">{step.done ? <CheckCircle2 className="size-5" /> : <Hourglass className="size-5" />}</span>
            <div><p className="text-sm font-bold">{step.title}</p><p className="text-sm text-muted-foreground">{step.text}</p></div>
          </div>
          {latest && (
            <div className="mt-4 flex min-h-11 items-center justify-between gap-2 border-t border-line">
              <span className="text-sm text-muted-foreground">Amount requested</span>
              <strong className="font-display text-xl font-extrabold tracking-[-.03em] tabular">{money(latest.requested_amount)}</strong>
            </div>
          )}
          <Button asChild className="mt-auto w-full"><Link href={step.href}>{step.cta} <ArrowRight /></Link></Button>
        </Card>
      </div>

      <Card className="min-w-0">
        <div className="flex flex-wrap items-center justify-between gap-2 px-5 py-3 sm:px-6">
          <div><h2 className="font-display text-lg font-extrabold tracking-[-.035em]">Recent activity</h2><p className="mt-1 text-sm text-muted-foreground">Updates about your applications.</p></div>
          <Button variant="ghost" className="px-2 text-brass" asChild><Link href="/student/notifications">View all <ArrowRight /></Link></Button>
        </div>
        {!notes.data?.items.length ? <p className="border-t border-line px-5 py-4 text-sm text-muted-foreground sm:px-6">No notifications yet.</p> : (
          <ul className="divide-y divide-line border-t border-line">
            {notes.data.items.map((n) => (
              <li key={n.id} className="flex items-center gap-3 px-5 py-3 text-sm sm:px-6">
                <span className={`grid size-9 shrink-0 place-items-center rounded-lg ${n.category === "success" ? "bg-success-well text-success" : "bg-raised text-muted-foreground"}`}>
                  {n.category === "success" ? <CheckCircle2 className="size-[17px]" /> : <Bell className="size-[17px]" />}
                </span>
                <div className="min-w-0 flex-1"><p className="font-bold">{n.title}</p><p className="text-muted-foreground">{datetime(n.created_at)}</p></div>
              </li>
            ))}
          </ul>
        )}
      </Card>
    </div>
  );
}
