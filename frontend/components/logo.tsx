import { cn } from "@/lib/utils";

/** EdVance wordmark with a line-drawn mortarboard. Use `light` on pine. */
export function Logo({ className, light = false }: { className?: string; light?: boolean }) {
  return (
    <span className={cn("inline-flex items-center gap-2.5 text-[23px] font-bold tracking-[-.02em]", light ? "text-white" : "text-pine", className)}>
      <svg aria-hidden="true" width={28} height={28} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round">
        <path d="m2.5 9 9.5-4 9.5 4-9.5 4L2.5 9Z" />
        <path d="M6 11v5c3.5 2.4 8.5 2.4 12 0v-5m3.5-2v5.5" />
      </svg>
      EdVance
    </span>
  );
}
