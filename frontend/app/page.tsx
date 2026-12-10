import Link from "next/link";
import { ArrowRight, FileSearch, GitCompareArrows, ScanText, ShieldCheck, Scale, UserCheck } from "lucide-react";
import { Logo } from "@/components/logo";
import { Button } from "@/components/ui/button";

const features = [
  { icon: ScanText, title: "OCR & document intelligence", text: "Every upload is validated, read with OCR, classified and converted into structured fields with confidence scores and page references." },
  { icon: FileSearch, title: "Completeness checks", text: "A configurable checklist per loan product identifies missing, unreadable, expired and duplicate documents before an officer opens the file." },
  { icon: GitCompareArrows, title: "Cross-document validation", text: "Names, dates of birth, institutions, courses, scores, income and fees are compared across the form and every document." },
  { icon: ShieldCheck, title: "Anomaly screening", text: "Editing-software metadata, missing pages and duplicate files are flagged for human verification, never treated as proof." },
  { icon: UserCheck, title: "Officer verification workspace", text: "Original document beside the extracted data. Confirm, correct and resolve with a complete, reasoned audit trail." },
  { icon: Scale, title: "Configurable eligibility rules", text: "Bank-specific rules are evaluated with rule-by-rule explanations. Final lending decisions stay with authorised staff." },
];

export default function Landing() {
  return (
    <div className="min-h-screen bg-background">
      <header className="border-b bg-card">
        <div className="mx-auto flex h-16 max-w-6xl items-center justify-between px-4 sm:px-6">
          <Logo />
          <div className="flex items-center gap-2">
            <Button variant="ghost" asChild><Link href="/login">Sign in</Link></Button>
            <Button asChild><Link href="/register">Apply for a loan</Link></Button>
          </div>
        </div>
      </header>

      <section className="mx-auto grid max-w-6xl gap-10 px-4 py-14 sm:px-6 lg:grid-cols-[1.1fr_1fr] lg:py-20">
        <div>
          <p className="mb-3 inline-flex items-center rounded-full border bg-card px-3 py-1 text-xs font-medium text-muted-foreground">Education loan operations platform</p>
          <h1 className="text-3xl font-semibold leading-tight tracking-tight text-foreground sm:text-4xl">
            Quality-check education loan files in minutes, not days.
          </h1>
          <p className="mt-4 max-w-xl text-base text-muted-foreground">
            EDVANCE automates the repetitive document review behind every education loan: it reads, classifies, extracts and cross-checks applicant documents, then routes each file as PASS, REVIEW or INCOMPLETE so officers spend time only where judgement is needed.
          </p>
          <div className="mt-7 flex flex-wrap gap-3">
            <Button size="lg" asChild><Link href="/register">Start an application <ArrowRight /></Link></Button>
            <Button size="lg" variant="outline" asChild><Link href="/login">Staff sign in</Link></Button>
          </div>
        </div>
        <div className="rounded-xl border bg-card p-5 shadow-sm">
          <div className="mb-4 flex items-center justify-between">
            <div>
              <p className="text-xs font-medium uppercase tracking-wide text-muted-foreground">Quality-check pipeline</p>
              <p className="text-sm font-semibold">Every application, every document</p>
            </div>
          </div>
          <ol className="space-y-2.5">
            {["Ingestion & file validation", "Document classification", "OCR & field extraction", "Completeness checking", "Cross-document validation", "Anomaly screening", "QC report: PASS · REVIEW · INCOMPLETE"].map((s, i) => (
              <li key={s} className="flex items-center gap-3 rounded-lg border bg-background px-3 py-2.5 text-sm">
                <span className="grid size-6 place-items-center rounded-full bg-primary text-xs font-semibold text-white">{i + 1}</span>
                {s}
              </li>
            ))}
          </ol>
          <p className="mt-4 text-xs text-muted-foreground">A QC PASS confirms completeness and consistency only. It is not a loan approval.</p>
        </div>
      </section>

      <section className="border-t bg-card">
        <div className="mx-auto grid max-w-6xl gap-4 px-4 py-14 sm:grid-cols-2 sm:px-6 lg:grid-cols-3">
          {features.map((f) => (
            <div key={f.title} className="rounded-xl border bg-background p-5">
              <f.icon className="size-5 text-primary" />
              <h3 className="mt-3 font-semibold">{f.title}</h3>
              <p className="mt-1.5 text-sm text-muted-foreground">{f.text}</p>
            </div>
          ))}
        </div>
      </section>
      <footer className="border-t py-6 text-center text-xs text-muted-foreground">EDVANCE MVP · Demonstration environment with synthetic data only</footer>
    </div>
  );
}
