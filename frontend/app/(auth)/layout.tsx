import Link from "next/link";
import { Logo } from "@/components/logo";

export default function AuthLayout({ children }: { children: React.ReactNode }) {
  return (
    <div className="grid min-h-screen lg:grid-cols-2">
      <div className="hidden flex-col justify-between bg-primary p-10 text-white lg:flex">
        <Link href="/"><Logo light /></Link>
        <div className="max-w-md">
          <h2 className="text-2xl font-semibold leading-snug">Faster, more accurate education loan processing.</h2>
          <p className="mt-3 text-sm text-white/70">Automated document intelligence with a human in the loop for every decision that matters.</p>
        </div>
        <p className="text-xs text-white/50">Demonstration environment. Use synthetic data only.</p>
      </div>
      <div className="flex items-center justify-center p-6">
        <div className="w-full max-w-sm">
          <div className="mb-8 lg:hidden"><Link href="/"><Logo /></Link></div>
          {children}
        </div>
      </div>
    </div>
  );
}
