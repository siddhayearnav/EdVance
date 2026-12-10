import { cn } from "@/lib/utils";

export function Logo({ className, light = false }: { className?: string; light?: boolean }) {
  return (
    <span className={cn("inline-flex items-center gap-2 font-semibold tracking-tight", light ? "text-white" : "text-primary", className)}>
      <span className={cn("grid size-8 place-items-center rounded-lg", light ? "bg-white/15" : "bg-primary text-white")}>
        <svg viewBox="0 0 24 24" className="size-4" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round">
          <path d="M3 9l9-5 9 5-9 5-9-5z" />
          <path d="M7 11.5V16c0 1.5 2.5 3 5 3s5-1.5 5-3v-4.5" />
        </svg>
      </span>
      <span className="text-lg">EDVANCE</span>
    </span>
  );
}
