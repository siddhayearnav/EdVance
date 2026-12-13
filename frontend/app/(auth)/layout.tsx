import Link from "next/link";
import { Logo } from "@/components/logo";
import { StepsIllustration } from "@/components/steps-illustration";

export default function AuthLayout({ children }: { children: React.ReactNode }) {
  return (
    <main className="grid min-h-dvh bg-panel lg:grid-cols-[.92fr_1.08fr]">
      <section className="relative isolate flex min-h-[235px] flex-col overflow-hidden border-line bg-linear-to-br from-rail to-raised p-6 sm:p-10 lg:min-h-dvh lg:border-r lg:p-14">
        <Link href="/" className="self-start"><Logo /></Link>
        <div className="relative z-10 mt-9 lg:mt-[14vh]">
          <p className="text-sm font-bold uppercase tracking-[.15em] text-brass">Education loan quality assurance</p>
          <h1 className="mt-4 max-w-[570px] font-display text-3xl leading-[1.06] font-extrabold tracking-[-.06em] sm:text-5xl xl:text-[62px]">
            A clearer path from application to approval.
          </h1>
        </div>
        <StepsIllustration className="mt-auto hidden w-full max-w-[620px] self-center pt-5 lg:block" />
        <p className="mt-5 hidden text-sm text-muted-foreground lg:block">Automated document checks with a human in the loop for every decision that matters.</p>
      </section>
      <section className="flex items-center justify-center px-6 py-12 sm:p-12">
        <div className="w-full max-w-[412px]">{children}</div>
      </section>
    </main>
  );
}
