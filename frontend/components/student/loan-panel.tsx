"use client";
import Link from "next/link";
import { ArrowRight, Banknote, CalendarClock, ChevronDown, Landmark, Wallet } from "lucide-react";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Alert, Progress } from "@/components/ui/misc";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { KeyValue, LoadingBlock, StatCard } from "@/components/common";
import { PayoutBadge, nextPayout, paidTotal } from "@/components/shared/payouts";
import { useApi } from "@/hooks/use-api";
import { day, money } from "@/lib/utils";
import type { Decision, Installment, Payout, RepaymentPlan } from "@/types";

function payoutNote(p: Payout): string {
  if (p.status === "released") return `Paid on ${day(p.paid_on)}${p.reference ? ` · Ref ${p.reference}` : ""}`;
  if (p.status === "cancelled") return `Cancelled${p.cancel_reason ? `: ${p.cancel_reason}` : ""}`;
  return `Due ${day(p.scheduled_date)}`;
}

function LoanStats({ decision, plan }: { decision: Decision; plan: RepaymentPlan }) {
  const payouts = decision.disbursements ?? [];
  const next = nextPayout(payouts);
  return (
    <div className="grid gap-3 sm:grid-cols-2 lg:gap-4 xl:grid-cols-4">
      <StatCard label="Approved amount" value={money(decision.sanctioned_amount)} hint={`${plan.interest_rate}% a year for ${plan.tenure_months} months`} icon={Landmark} />
      <StatCard label="Paid out so far" value={money(paidTotal(payouts))} hint={`of ${money(decision.sanctioned_amount)}`} icon={Banknote} tone="success" />
      <StatCard label="Next payout" value={next ? money(next.amount) : "—"} hint={next ? `Due ${day(next.scheduled_date)}` : "Nothing scheduled"} icon={CalendarClock} tone="info" />
      <StatCard label="Monthly payment" value={money(plan.monthly_payment)} hint={`Estimated from ${day(plan.first_payment_date)}`} icon={Wallet} tone="warning" />
    </div>
  );
}

/** Payouts drawn to scale and the monthly payment, for the student overview. */
export function LoanSummary({ applicationId }: { applicationId: string }) {
  const decision = useApi<Decision | null>(`/applications/${applicationId}/decision`);
  const plan = useApi<RepaymentPlan | null>(`/applications/${applicationId}/repayment-plan`);
  if (!decision.data || !plan.data) return null;
  const approved = decision.data.sanctioned_amount ?? 0;
  const payouts = (decision.data.disbursements ?? []).filter((p) => p.status !== "cancelled").sort((a, b) => a.scheduled_date.localeCompare(b.scheduled_date));
  const next = nextPayout(payouts);
  const unplanned = approved - payouts.reduce((t, p) => t + p.amount, 0);
  const parts = [
    ...payouts.map((p) => ({
      key: p.id, amount: p.amount,
      label: p.status === "released" ? "Paid" : p.id === next?.id ? "Next" : "Planned",
      when: day(p.status === "released" ? p.paid_on : p.scheduled_date),
      colour: p.status === "released" ? "bg-pine" : p.id === next?.id ? "bg-apricot" : "bg-sage",
    })),
    ...(unplanned > 0 ? [{ key: "unplanned", amount: unplanned, label: "Not scheduled yet", when: "", colour: "bg-line" }] : []),
  ];
  return (
    <section aria-label="Your loan" className="grid gap-5 lg:grid-cols-[minmax(0,1.8fr)_minmax(280px,1fr)]">
      <Card className="min-w-0 p-5 sm:p-7">
        <div className="mb-5 flex flex-wrap items-baseline justify-between gap-x-5 gap-y-1">
          <h2 className="text-xl font-semibold tracking-[-.015em]">Payouts</h2>
          <p className="text-muted-foreground">{money(paidTotal(payouts))} of {money(approved)} paid</p>
        </div>
        <div aria-hidden="true" className="flex h-14 gap-1 overflow-hidden rounded-md">
          {parts.map((p) => <span key={p.key} className={`min-w-1 ${p.colour}`} style={{ flex: `${p.amount} 1 0` }} />)}
        </div>
        <ul className="mt-4 grid grid-cols-[repeat(auto-fit,minmax(130px,1fr))] gap-x-5 gap-y-4">
          {parts.map((p) => (
            <li key={p.key} className="flex gap-2.5">
              <span aria-hidden="true" className={`mt-1.5 size-3.5 shrink-0 rounded-sm ${p.colour}`} />
              <span><span className="tabular block text-lg leading-snug font-semibold tracking-[-.015em]">{money(p.amount)}</span><span className="block text-sm text-muted-foreground">{p.label}{p.when && <><br />{p.when}</>}</span></span>
            </li>
          ))}
        </ul>
      </Card>
      <div className="flex min-w-0 flex-col justify-between gap-5 rounded-[10px] bg-sage p-5 sm:p-7">
        <h2 className="text-xl font-semibold tracking-[-.015em]">Monthly payment</h2>
        <div>
          <p className="tabular text-[clamp(36px,3.6vw,50px)] leading-none font-semibold tracking-[-.035em]">{money(plan.data.monthly_payment)}</p>
          <p className="mt-2.5">Estimated, from {day(plan.data.first_payment_date)} for {plan.data.tenure_months} months at {plan.data.interest_rate}% a year.</p>
        </div>
        <Link href={`/student/applications/${applicationId}`} className="inline-flex min-h-11 items-center gap-2 self-start font-semibold text-pine hover:underline">See the repayment plan <ArrowRight className="size-4" /></Link>
      </div>
    </section>
  );
}

function byYear(rows: Installment[]): [string, Installment[]][] {
  const years = new Map<string, Installment[]>();
  for (const r of rows) {
    const y = r.due_date.slice(0, 4);
    years.set(y, [...(years.get(y) ?? []), r]);
  }
  return [...years];
}

const sum = (rows: Installment[], key: "payment" | "principal" | "interest") => rows.reduce((t, r) => t + r[key], 0);

/** Payouts and the month-by-month repayment plan of an approved loan. */
export function LoanPanel({ applicationId, decision }: { applicationId: string; decision: Decision }) {
  const { data: plan, error } = useApi<RepaymentPlan | null>(`/applications/${applicationId}/repayment-plan`);
  const payouts = decision.disbursements ?? [];
  const approved = decision.sanctioned_amount ?? 0;
  if (error) return <Alert variant="danger" className="mb-6">{error}</Alert>;
  if (!plan) return <LoadingBlock rows={3} />;
  return (
    <div className="mb-6 space-y-6">
      <LoanStats decision={decision} plan={plan} />
      <div className="grid items-start gap-6 lg:grid-cols-[1fr_1.4fr]">
        <Card>
          <CardHeader><CardTitle>Payouts</CardTitle><CardDescription>Parts of your loan paid to your institution</CardDescription></CardHeader>
          <CardContent className="space-y-4">
            <Progress value={approved ? Math.round((paidTotal(payouts) / approved) * 100) : 0} />
            {!payouts.length ? <p className="text-sm text-muted-foreground">No payouts are scheduled yet. We&apos;ll notify you when one is.</p> : (
              <ul className="divide-y divide-line">
                {payouts.map((p) => (
                  <li key={p.id} className="flex items-start justify-between gap-3 py-3 text-sm first:pt-0 last:pb-0">
                    <div className="min-w-0">
                      <p className="font-semibold tabular">{money(p.amount)}</p>
                      <p className="break-words text-muted-foreground">{p.payee}</p>
                      <p className="break-words text-muted-foreground">{payoutNote(p)}</p>
                    </div>
                    <PayoutBadge status={p.status} />
                  </li>
                ))}
              </ul>
            )}
          </CardContent>
        </Card>
        <Card className="min-w-0">
          <CardHeader><CardTitle>Repayment plan</CardTitle><CardDescription>Open a year to see each month</CardDescription></CardHeader>
          <CardContent className="space-y-4">
            <KeyValue cols={3} items={[["Total interest", money(plan.total_interest)], ["Total to repay", money(plan.total_payment)], ["Payments", `${day(plan.first_payment_date)} to ${day(plan.last_payment_date)}`]]} />
            <Alert variant="info" title="This is an estimate">
              It assumes the full approved amount is paid out, and payments start {plan.grace_months ? `at least ${plan.grace_months} months after ` : "after "}{plan.starts_after_course ? "your course ends" : "your loan was approved"}. Interest that builds up before the first payment is not included. Your bank confirms the final schedule.
            </Alert>
            <div className="divide-y divide-line rounded-lg border border-line">
              {byYear(plan.installments).map(([year, rows]) => (
                <details key={year} className="group">
                  <summary className="flex min-h-11 cursor-pointer list-none items-center gap-3 px-4 py-2 text-sm hover:bg-raised/50 [&::-webkit-details-marker]:hidden">
                    <ChevronDown className="size-4 shrink-0 text-muted-foreground transition-transform group-open:rotate-180" />
                    <span className="font-semibold">{year}</span>
                    <span className="text-muted-foreground">{rows.length} {rows.length === 1 ? "payment" : "payments"}</span>
                    <span className="ml-auto text-right font-semibold tabular">{money(sum(rows, "payment"))}</span>
                  </summary>
                  <Table>
                    <TableHeader><TableRow><TableHead>Due</TableHead><TableHead className="text-right">Payment</TableHead><TableHead className="text-right">Loan</TableHead><TableHead className="text-right">Interest</TableHead><TableHead className="text-right">Left to repay</TableHead></TableRow></TableHeader>
                    <TableBody>
                      {rows.map((r) => (
                        <TableRow key={r.number}>
                          <TableCell className="whitespace-nowrap">{day(r.due_date)}</TableCell>
                          <TableCell className="text-right tabular">{money(r.payment)}</TableCell>
                          <TableCell className="text-right tabular">{money(r.principal)}</TableCell>
                          <TableCell className="text-right tabular">{money(r.interest)}</TableCell>
                          <TableCell className="text-right tabular">{money(r.balance)}</TableCell>
                        </TableRow>
                      ))}
                    </TableBody>
                  </Table>
                </details>
              ))}
            </div>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
