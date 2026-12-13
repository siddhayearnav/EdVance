import { cn } from "@/lib/utils";

/** EdVance wordmark from the Figma design: brass mortarboard tile, Manrope wordmark, brass full stop. */
export function Logo({ className, size = "md" }: { className?: string; size?: "sm" | "md"; light?: boolean }) {
  const sm = size === "sm";
  return (
    <span className={cn("inline-flex items-center gap-2.5 font-display font-extrabold tracking-[-.055em] text-foreground", sm ? "text-[19px]" : "text-[23px]", className)}>
      <span className={cn("grid place-items-center rounded-[10px] bg-brass text-rail", sm ? "size-8" : "size-9")}>
        <svg aria-hidden="true" width={sm ? 21 : 24} height={sm ? 21 : 24} viewBox="0 0 24 24" fill="none">
          <path d="m2.5 9 9.5-4 9.5 4-9.5 4L2.5 9Z" stroke="currentColor" strokeWidth="1.65" strokeLinejoin="round" />
          <path d="M6 11v5c3.5 2.4 8.5 2.4 12 0v-5m3.5-2v5.5" stroke="currentColor" strokeWidth="1.65" strokeLinecap="round" strokeLinejoin="round" />
        </svg>
      </span>
      <span>EdVance<span className="text-brass">.</span></span>
    </span>
  );
}
