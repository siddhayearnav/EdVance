"use client";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { CheckCircle2 } from "lucide-react";
import { toast } from "sonner";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { LoadingBlock, PageHeader } from "@/components/common";
import { useApi } from "@/hooks/use-api";
import { api, errorMessage } from "@/lib/api";
import { cn, money } from "@/lib/utils";
import type { Application, LoanProduct } from "@/types";

export default function NewApplication() {
  const router = useRouter();
  const { data: products, loading } = useApi<LoanProduct[]>("/catalog/loan-products");
  const [selected, setSelected] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function start() {
    setBusy(true);
    try {
      const app = await api.post<Application>("/applications", { loan_product_id: selected });
      toast.success(`Draft ${app.reference_no} created`);
      router.push(`/student/applications/${app.id}/edit`);
    } catch (e) {
      toast.error(errorMessage(e));
      setBusy(false);
    }
  }

  return (
    <>
      <PageHeader title="New loan application" description="Choose the loan product that matches your course. You can save your progress at every step." />
      {loading ? <LoadingBlock /> : (
        <div className="grid gap-4 md:grid-cols-3">
          {products?.map((p) => (
            <button key={p.id} type="button" onClick={() => setSelected(p.id)} className="text-left">
              <Card className={cn("h-full transition-colors hover:border-ring", selected === p.id && "border-primary ring-2 ring-primary/20")}>
                <CardHeader>
                  <div className="flex items-start justify-between gap-2">
                    <CardTitle>{p.name}</CardTitle>
                    {selected === p.id && <CheckCircle2 className="size-5 text-primary" />}
                  </div>
                  <CardDescription>{p.description}</CardDescription>
                </CardHeader>
                <CardContent className="space-y-1 text-sm">
                  <p><span className="text-muted-foreground">Amount:</span> {money(p.min_amount)} – {money(p.max_amount)}</p>
                  <p><span className="text-muted-foreground">Indicative rate:</span> {p.interest_rate}% p.a.</p>
                  <p><span className="text-muted-foreground">Tenure:</span> up to {p.max_tenure_months / 12} years · moratorium {p.moratorium_months} months</p>
                  {p.collateral_threshold && <p className="text-xs text-muted-foreground">Collateral needed above {money(p.collateral_threshold)}</p>}
                </CardContent>
              </Card>
            </button>
          ))}
        </div>
      )}
      <div className="mt-6 flex justify-end">
        <Button size="lg" disabled={!selected} loading={busy} onClick={start}>Start application</Button>
      </div>
    </>
  );
}
