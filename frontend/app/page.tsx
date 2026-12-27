import Link from "next/link";
import { Arches } from "@/components/arches";
import { Logo } from "@/components/logo";
import { Button } from "@/components/ui/button";

const audiences = [
  {
    title: "If you are a student",
    points: [
      ["Save and come back", "Your draft waits for you between sections."],
      ["Know what is missing", "If a document is unreadable or expired, you are told which one."],
      ["See your money", "After sanction, every payout and your monthly payment are on one page."],
    ],
  },
  {
    title: "If you work at the bank",
    points: [
      ["Files arrive already read", "Names, dates, courses, income and fees are extracted and compared."],
      ["Look only where it matters", "The original sits beside the extracted data, with the mismatch marked."],
      ["You decide", "Checks assist staff. Lending decisions stay with authorised officers."],
    ],
  },
];

export default function Landing() {
  return (
    <div className="flex min-h-dvh flex-col bg-deep">
      <section className="on-pine bg-pine text-white">
        <header className="mx-auto flex max-w-[1360px] flex-wrap items-center justify-between gap-x-6 gap-y-1 px-5 py-5 sm:px-10">
          <Logo light />
          <nav aria-label="Main" className="flex gap-7 font-semibold">
            <Link href="/login" className="inline-flex min-h-11 items-center hover:underline">Sign in</Link>
            <Link href="/register" className="inline-flex min-h-11 items-center hover:underline">Create an account</Link>
          </nav>
        </header>
        <div className="mx-auto flex max-w-[1360px] flex-col gap-6 px-5 pt-8 pb-10 sm:px-10 lg:flex-row lg:items-end lg:justify-between lg:gap-16 lg:pt-14 lg:pb-14">
          <h1 className="max-w-[760px] text-[clamp(40px,5.2vw,74px)] leading-[1.02] font-semibold tracking-[-.035em] text-balance">Five steps between you and your degree.</h1>
          <div className="lg:w-[420px] lg:shrink-0">
            <p className="mb-6 text-lg text-[#dbe8e1]">Apply for an education loan, upload your documents once, and see exactly where your file stands until it is sanctioned.</p>
            <Button size="lg" variant="accent" asChild><Link href="/register">Start your application</Link></Button>
          </div>
        </div>
        <Arches className="pb-10" notes={["Seven short sections", "Upload each one once", "Read and compared", "Tested against bank rules", "Decided by an officer"]} />
      </section>

      <section className="grid flex-1 lg:grid-cols-2">
        {audiences.map((a, i) => (
          <div key={a.title} className={i ? "bg-sage" : "bg-panel"}>
            <div className={`px-5 py-12 sm:px-10 lg:max-w-[680px] lg:py-[72px] ${i ? "" : "lg:ml-auto"}`}>
              <h2 className="text-[26px] leading-tight font-semibold tracking-[-.02em]">{a.title}</h2>
              <ul className="mt-5 space-y-[18px]">
                {a.points.map(([title, text]) => (
                  <li key={title}><p className="text-lg font-semibold">{title}</p><p className="text-ink/85">{text}</p></li>
                ))}
              </ul>
            </div>
          </div>
        ))}
      </section>

      <footer className="bg-deep text-white">
        <div className="mx-auto flex max-w-[1360px] flex-wrap items-center justify-between gap-x-10 gap-y-3 px-5 py-7 sm:px-10">
          <Logo light className="text-xl" />
          <p className="max-w-[62ch] text-[15px] text-sage">A quality-check pass confirms completeness and consistency only. It is not a loan approval. Demonstration environment with synthetic data only.</p>
        </div>
      </footer>
    </div>
  );
}
