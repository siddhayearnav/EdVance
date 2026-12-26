import Link from "next/link";
import { cn, date, money } from "@/lib/utils";
import type { ApplicationSummary } from "@/types";

const LANES = [
  { status: "MANUAL_REVIEW", title: "Manual review", hint: "Resolve what differs", colour: "bg-apricot text-deep" },
  { status: "QC_CLEARED", title: "Ready for eligibility", hint: "Run the bank rules", colour: "bg-pine text-white" },
  { status: "ELIGIBILITY_ASSESSED", title: "Awaiting decision", hint: "Approve or decline", colour: "bg-pine text-white" },
  { status: "INCOMPLETE", title: "Returned to student", hint: "Waiting for corrections", colour: "bg-line text-ink" },
];
const SHOWN = 5;

/** The officer's assigned files, one column per thing there is to do with them. */
export function ReviewLanes({ items, counts }: { items: ApplicationSummary[]; counts?: Record<string, number> }) {
  return (
    <div className="grid items-start gap-x-3.5 gap-y-7 sm:grid-cols-2 xl:grid-cols-4">
      {LANES.map((lane) => {
        const files = items.filter((a) => a.status === lane.status);
        const total = counts?.[lane.status] ?? files.length;
        const more = total - Math.min(files.length, SHOWN);
        return (
          <section key={lane.status} className="min-w-0 space-y-2.5">
            <div className={cn("flex items-center justify-between gap-3 rounded-lg px-[18px] py-4", lane.colour)}>
              <div className="min-w-0"><h2 className="text-lg leading-tight font-semibold">{lane.title}</h2><p className="mt-0.5 text-sm">{lane.hint}</p></div>
              <span className="tabular text-[38px] leading-none font-semibold tracking-[-.03em]">{total}</span>
            </div>
            {!files.length && <p className="px-[18px] py-2 text-sm text-muted-foreground">No files here.</p>}
            {files.slice(0, SHOWN).map((a) => (
              <Link key={a.id} href={`/manager/applications/${a.id}`} className="block rounded-lg bg-panel p-[18px] outline-offset-2 transition-shadow hover:shadow-[0_0_0_2px_var(--pine)]">
                <span className="flex flex-wrap justify-between gap-x-3 text-lg leading-snug font-semibold tracking-[-.01em]"><span>{a.applicant_name}</span><span className="tabular whitespace-nowrap">{money(a.requested_amount)}</span></span>
                <span className="mt-1 block">{a.course_name}</span>
                <span className="block text-sm text-muted-foreground">{a.institution_name}</span>
                <span className="mt-3 flex flex-wrap justify-between gap-x-3 text-sm text-muted-foreground"><span>{a.reference_no}</span><span className="whitespace-nowrap">{date(a.submitted_at)}</span></span>
              </Link>
            ))}
            {more > 0 && files.length > 0 && <Link href="/manager/applications" className="inline-flex min-h-11 items-center px-[18px] text-sm font-semibold text-pine hover:underline">{more} more in All applications</Link>}
          </section>
        );
      })}
    </div>
  );
}
