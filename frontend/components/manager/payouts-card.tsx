"use client";
import { useState } from "react";
import { Check, X } from "lucide-react";
import { toast } from "sonner";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Field } from "@/components/ui/label";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { ErrorText } from "@/components/common";
import { ReasonDialog } from "@/components/manager/reason-dialog";
import { PayoutBadge, paidTotal } from "@/components/shared/payouts";
import { api, errorMessage } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { day, money } from "@/lib/utils";
import type { Application, Decision, Payout } from "@/types";

/** Today's date in India as YYYY-MM-DD, matching the backend's check on paid dates. */
const today = () => new Date().toLocaleDateString("en-CA", { timeZone: "Asia/Kolkata" });

function MarkPaidDialog({ payout, onClose, onSubmit }: { payout: Payout; onClose: () => void; onSubmit: (body: { paid_on: string; reference: string | null }) => Promise<void> }) {
  const [paidOn, setPaidOn] = useState(today);
  const [reference, setReference] = useState(payout.reference ?? "");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submit() {
    setBusy(true);
    setError(null);
    try {
      await onSubmit({ paid_on: paidOn, reference: reference.trim() || null });
    } catch (e) {
      setError(errorMessage(e));
      setBusy(false);
    }
  }
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Mark payout {payout.tranche_no} as paid?</DialogTitle>
          <DialogDescription>This records {money(payout.amount)} to {payout.payee} as already paid. EdVance does not move any money. The student is notified, and this cannot be undone.</DialogDescription>
        </DialogHeader>
        <Field label="Paid on" required><Input type="date" max={today()} value={paidOn} onChange={(e) => setPaidOn(e.target.value)} /></Field>
        <Field label="Bank reference" hint="Optional. The student can see it."><Input maxLength={64} value={reference} onChange={(e) => setReference(e.target.value)} /></Field>
        <ErrorText>{error}</ErrorText>
        <DialogFooter>
          <Button variant="outline" onClick={onClose}>Close</Button>
          <Button variant="success" onClick={submit} loading={busy} disabled={!paidOn}>Mark as paid</Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

export function PayoutsCard({ app, decision, onChange }: { app: Application; decision: Decision; onChange: () => void }) {
  const { user } = useAuth();
  const [form, setForm] = useState({ amount: "", payee: app.institution_name || "", scheduled_date: "" });
  const [paying, setPaying] = useState<Payout | null>(null);
  const [cancelling, setCancelling] = useState<Payout | null>(null);
  const payouts = decision.disbursements ?? [];
  const planned = payouts.filter((p) => p.status !== "cancelled").reduce((s, p) => s + p.amount, 0);
  const canManage = !!user?.can_record_decisions;
  const base = `/applications/${app.id}/disbursements`;

  async function schedule() {
    try {
      await api.post(base, { amount: Number(form.amount), payee: form.payee, scheduled_date: form.scheduled_date });
      toast.success("Payout scheduled");
      setForm({ ...form, amount: "", scheduled_date: "" });
      onChange();
    } catch (e) {
      toast.error(errorMessage(e));
    }
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle>Payouts</CardTitle>
        <CardDescription>{money(paidTotal(payouts))} paid · {money((decision.sanctioned_amount ?? 0) - planned)} left to schedule</CardDescription>
      </CardHeader>
      <CardContent className="space-y-4">
        {payouts.length ? (
          <Table>
            <TableHeader><TableRow><TableHead>#</TableHead><TableHead>Amount</TableHead><TableHead>Payee</TableHead><TableHead>Due</TableHead><TableHead>Status</TableHead>{canManage && <TableHead />}</TableRow></TableHeader>
            <TableBody>
              {payouts.map((p) => (
                <TableRow key={p.id}>
                  <TableCell>{p.tranche_no}</TableCell>
                  <TableCell className="tabular">{money(p.amount)}</TableCell>
                  <TableCell>{p.payee}</TableCell>
                  <TableCell className="whitespace-nowrap">{day(p.scheduled_date)}</TableCell>
                  <TableCell>
                    <PayoutBadge status={p.status} />
                    {p.paid_on && <p className="mt-1 text-xs text-muted-foreground">{day(p.paid_on)}{p.reference && ` · Ref ${p.reference}`}</p>}
                    {p.cancel_reason && <p className="mt-1 text-xs text-muted-foreground">{p.cancel_reason}</p>}
                  </TableCell>
                  {canManage && (
                    <TableCell>
                      {p.status === "scheduled" && (
                        <div className="flex justify-end gap-2">
                          <Button size="sm" variant="success" onClick={() => setPaying(p)} aria-label={`Mark payout ${p.tranche_no} as paid`}><Check /> Mark paid</Button>
                          <Button size="sm" variant="outline" onClick={() => setCancelling(p)} aria-label={`Cancel payout ${p.tranche_no}`}><X /> Cancel</Button>
                        </div>
                      )}
                    </TableCell>
                  )}
                </TableRow>
              ))}
            </TableBody>
          </Table>
        ) : <p className="text-sm text-muted-foreground">No payouts scheduled.</p>}
        {canManage && (
          <div className="grid gap-3 sm:grid-cols-4 sm:items-end">
            <Field label="Amount (₹)"><Input type="number" value={form.amount} onChange={(e) => setForm({ ...form, amount: e.target.value })} /></Field>
            <Field label="Payee"><Input value={form.payee} onChange={(e) => setForm({ ...form, payee: e.target.value })} /></Field>
            <Field label="Due date"><Input type="date" value={form.scheduled_date} onChange={(e) => setForm({ ...form, scheduled_date: e.target.value })} /></Field>
            <Button variant="outline" onClick={schedule} disabled={!form.amount || !form.scheduled_date}>Schedule payout</Button>
          </div>
        )}
      </CardContent>
      {paying && (
        <MarkPaidDialog payout={paying} onClose={() => setPaying(null)}
          onSubmit={async (body) => {
            await api.post(`${base}/${paying.id}/mark-paid`, body);
            toast.success("Payout marked as paid");
            setPaying(null);
            onChange();
          }} />
      )}
      <ReasonDialog open={!!cancelling} onOpenChange={(o) => !o && setCancelling(null)} title={`Cancel payout ${cancelling?.tranche_no ?? ""}?`} variant="destructive" confirmLabel="Cancel payout" minLength={3}
        description="The amount becomes available to schedule again. The student is notified and sees your reason. This cannot be undone."
        onSubmit={async (reason) => {
          await api.post(`${base}/${cancelling!.id}/cancel`, { reason });
          toast.success("Payout cancelled");
          onChange();
        }} />
    </Card>
  );
}
