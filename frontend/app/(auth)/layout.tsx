import Link from "next/link";
import { Arches } from "@/components/arches";
import { Logo } from "@/components/logo";

export default function AuthLayout({ children }: { children: React.ReactNode }) {
  return (
    <main className="grid min-h-dvh grid-rows-[auto_1fr] bg-panel lg:grid-cols-[.92fr_1.08fr] lg:grid-rows-1">
      <section className="on-pine flex flex-col bg-pine text-white">
        <div className="p-6 sm:p-10 lg:p-14">
          <Link href="/" className="inline-block"><Logo light /></Link>
          <h1 className="mt-8 max-w-[570px] text-3xl leading-[1.05] font-semibold tracking-[-.035em] text-balance sm:text-5xl lg:mt-[10vh] xl:text-[58px]">
            A clearer path from application to approval.
          </h1>
        </div>
        <div className="mt-auto hidden bg-deep lg:block">
          <Arches labels={false} />
          <p className="px-14 pt-4 pb-8 text-[15px] text-sage">Automated document checks with a human in the loop for every decision that matters.</p>
        </div>
      </section>
      <section className="flex items-center justify-center px-6 py-12 sm:p-12">
        <div className="w-full max-w-[412px]">{children}</div>
      </section>
    </main>
  );
}
