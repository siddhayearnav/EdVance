"use client";
import Link from "next/link";
import { ArrowRight } from "lucide-react";
import { Arches } from "@/components/arches";
import { Card } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { EmptyState, LoadingBlock } from "@/components/common";
import { LoanSummary } from "@/components/student/loan-panel";
import { AppStatusBadge } from "@/components/status";
import { useApi } from "@/hooks/use-api";
import { useAuth } from "@/lib/auth";
import { date, money } from "@/lib/utils";
import type { ApplicationSummary, Notification, Paged } from "@/types";

/** Where an application sits on the path from draft to sanction (stage out of 5). */
const STAGE: Record<string, number> = {
  DRAFT: 1, SUBMITTED: 2, PROCESSING: 2, INCOMPLETE: 2, MANUAL_REVIEW: 3, QC_CLEARED: 3, ELIGIBILITY_ASSESSED: 4, SANCTIONED: 5,
};

/** The one thing to tell the student about an application, and where to go next. */
function summary(a: ApplicationSummary | undefined): { title: string; text: string; href: string; cta: string } {
  if (!a) return { title: "Welcome", text: "Start your education loan application. You can save a draft at any point.", href: "/student/applications/new", cta: "Start application" };
  const view = `/student/applications/${a.id}`;
  const loan = `${money(a.requested_amount)} for ${a.course_name || "your course"}.`;
  switch (a.status) {
    case "DRAFT": return { title: "Finish your application", text: `You are on step ${a.current_step} of 7. Last saved ${date(a.updated_at)}.`, href: `${view}/edit`, cta: "Continue application" };
    case "INCOMPLETE": return { title: "Your application needs a correction", text: "Some documents or details need attention before the review can continue.", href: view, cta: "Review and fix" };
    case "SANCTIONED": return { title: "Your loan is sanctioned", text: `For ${a.course_name || "your course"} at ${a.institution_name || "your institution"}.`, href: view, cta: "View loan" };
    case "REJECTED": case "WITHDRAWN": return { title: "Your application is closed", text: "You can start a new application at any time.", href: "/student/applications/new", cta: "New application" };
    case "ELIGIBILITY_ASSESSED": return { title: "Your application is awaiting a decision", text: `${loan} We will notify you when it is made.`, href: view, cta: "View application" };
    default: return { title: "Your application is being checked", text: `${loan} There is nothing you need to do right now.`, href: view, cta: "View application" };
  }
}

export default function StudentOverview() {
  const { user } = useAuth();
  const apps = useApi<Paged<ApplicationSummary>>("/applications?page_size=50");
  const notes = useApi<{ items: Notification[]; unread: number }>("/notifications?limit=5");
  const items = apps.data?.items || [];
  const byLatest = [...items].sort((a, b) => (b.updated_at || "").localeCompare(a.updated_at || ""));
  // An application waiting on the student comes first, whichever was touched last
  const main = byLatest.find((a) => a.status === "INCOMPLETE") ?? byLatest[0];
  const loan = byLatest.find((a) => a.status === "SANCTIONED");
  const s = summary(main);
  const stage = main ? STAGE[main.status] : 0;
  const firstName = user?.full_name.split(" ")[0];

  if (apps.loading && !apps.data) return <LoadingBlock rows={6} />;

  return (
    <div className="space-y-5">
      <section className="on-pine overflow-hidden rounded-[10px] bg-pine text-white">
        <div className="flex flex-col gap-5 p-6 sm:p-9 md:flex-row md:items-end md:justify-between md:gap-10">
          <div className="min-w-0">
            <h1 className="text-[clamp(30px,3.5vw,46px)] leading-[1.06] font-semibold tracking-[-.03em] text-balance">{s.title}, {firstName}.</h1>
            <p className="mt-2.5 text-[17px] text-[#dbe8e1]">{s.text}</p>
            {main && <p className="mt-1 text-sm text-sage">{main.reference_no}</p>}
          </div>
          <Button size="lg" variant="accent" className="self-start md:self-auto" asChild><Link href={s.href}>{s.cta}</Link></Button>
        </div>
        {stage !== undefined && <Arches stage={stage} short />}
      </section>

      {loan && <LoanSummary applicationId={loan.id} />}

      <Card className="min-w-0 pb-2">
        <div className="flex flex-wrap items-center justify-between gap-2 px-5 pt-4 pb-3 sm:px-7">
          <h2 className="text-xl font-semibold tracking-[-.015em]">Your applications</h2>
          <Button variant="ghost" className="-mr-3 px-3" asChild><Link href="/student/applications">View all <ArrowRight /></Link></Button>
        </div>
        {!items.length ? (
          <EmptyState title="No applications yet" description="Your applications appear here once you start one." />
        ) : (
          <ul className="px-5 sm:px-7">
            {byLatest.slice(0, 6).map((a) => (
              <li key={a.id} className="border-t border-line">
                <Link href={a.status === "DRAFT" ? `/student/applications/${a.id}/edit` : `/student/applications/${a.id}`} className="group flex flex-wrap items-center gap-x-5 gap-y-2 py-3.5">
                  <span className="min-w-0 flex-1 basis-[220px]">
                    <span className="block font-semibold group-hover:underline">{a.course_name || "Course not entered"}</span>
                    <span className="block text-sm text-muted-foreground">{a.institution_name || "Institution not entered"} · {a.reference_no}</span>
                  </span>
                  <AppStatusBadge status={a.status} />
                  <strong className="tabular ml-auto min-w-24 text-right text-[17px] font-semibold">{money(a.requested_amount)}</strong>
                </Link>
              </li>
            ))}
          </ul>
        )}
      </Card>

      <Card className="min-w-0 pb-2">
        <div className="flex flex-wrap items-center justify-between gap-2 px-5 pt-4 pb-3 sm:px-7">
          <h2 className="text-xl font-semibold tracking-[-.015em]">Recent updates</h2>
          <Button variant="ghost" className="-mr-3 px-3" asChild><Link href="/student/notifications">View all <ArrowRight /></Link></Button>
        </div>
        {!notes.data?.items.length ? <p className="px-5 pb-4 text-sm text-muted-foreground sm:px-7">No updates yet.</p> : (
          <ul className="px-5 sm:px-7">
            {notes.data.items.map((n) => (
              <li key={n.id} className="flex flex-wrap justify-between gap-x-5 border-t border-line py-3">
                <span className="font-semibold">{n.title}</span><span className="text-muted-foreground">{date(n.created_at)}</span>
              </li>
            ))}
          </ul>
        )}
      </Card>
    </div>
  );
}
