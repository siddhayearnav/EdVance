import Link from "next/link";
import { ArrowRight, FileSearch, GitCompareArrows, ScanText, ShieldCheck, Scale, UserCheck } from "lucide-react";
import { Logo } from "@/components/logo";
import { Button } from "@/components/ui/button";
import { StepsIllustration } from "@/components/steps-illustration";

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
    <div className="min-h-dvh bg-background">
      <header className="border-b border-line bg-rail">
        <div className="mx-auto flex min-h-[69px] max-w-6xl items-center justify-between px-4 sm:px-6">
          <Logo />
          <div className="flex items-center gap-2">
            <Button variant="ghost" asChild><Link href="/login">Sign in</Link></Button>
            <Button asChild><Link href="/register">Apply for a loan</Link></Button>
          </div>
        </div>
      </header>

      <section className="border-b border-line bg-linear-to-br from-rail to-raised">
        <div className="mx-auto grid max-w-6xl items-center gap-10 px-4 py-14 sm:px-6 lg:grid-cols-[1.1fr_1fr] lg:py-20">
          <div>
            <p className="text-sm font-bold uppercase tracking-[.15em] text-brass">Education loan operations platform</p>
            <h1 className="mt-4 font-display text-4xl leading-[1.06] font-extrabold tracking-[-.06em] sm:text-5xl xl:text-[58px]">
              Quality-check education loan files in minutes, not days.
            </h1>
            <p className="mt-5 max-w-xl text-base text-muted-foreground">
              EdVance automates the repetitive document review behind every education loan: it reads, classifies, extracts and cross-checks applicant documents, then routes each file as PASS, REVIEW or INCOMPLETE so officers spend time only where judgement is needed.
            </p>
            <div className="mt-7 flex flex-wrap gap-3">
              <Button size="lg" asChild><Link href="/register">Start an application <ArrowRight /></Link></Button>
              <Button size="lg" variant="secondary" asChild><Link href="/login">Staff sign in</Link></Button>
            </div>
          </div>
          <StepsIllustration className="hidden w-full max-w-[560px] justify-self-center lg:block" />
        </div>
      </section>

      <section className="mx-auto grid max-w-6xl gap-6 px-4 py-14 sm:px-6 lg:grid-cols-[1fr_1.4fr]">
        <div className="rounded-[16px] border border-line bg-panel p-5 sm:p-6">
          <p className="text-xs font-bold uppercase tracking-[.14em] text-muted-foreground">Quality-check pipeline</p>
          <h2 className="mt-1 font-display text-lg font-extrabold tracking-[-.035em]">Every application, every document</h2>
          <ol className="mt-4 space-y-2">
            {["Ingestion & file validation", "Document classification", "OCR & field extraction", "Completeness checking", "Cross-document validation", "Anomaly screening", "QC report: PASS · REVIEW · INCOMPLETE"].map((s, i) => (
              <li key={s} className="flex items-center gap-3 rounded-[9px] border border-line bg-raised px-3 py-2.5 text-sm font-bold">
                <span className="grid size-6 place-items-center rounded-full bg-brass text-xs font-bold text-rail">{i + 1}</span>
                {s}
              </li>
            ))}
          </ol>
          <p className="mt-4 text-xs text-muted-foreground">A QC PASS confirms completeness and consistency only. It is not a loan approval.</p>
        </div>
        <div className="grid gap-4 sm:grid-cols-2">
          {features.map((f) => (
            <div key={f.title} className="rounded-[16px] border border-line bg-panel p-5">
              <span className="grid size-9 place-items-center rounded-[9px] bg-raised text-brass"><f.icon className="size-[18px]" /></span>
              <h3 className="mt-3 font-bold">{f.title}</h3>
              <p className="mt-1.5 text-sm text-muted-foreground">{f.text}</p>
            </div>
          ))}
        </div>
      </section>
      <footer className="border-t border-line bg-rail py-6 text-center text-xs text-muted-foreground">EdVance · Demonstration environment with synthetic data only</footer>
    </div>
  );
}
