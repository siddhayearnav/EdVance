import { cn } from "@/lib/utils";

/** The five stages of a loan, in order. */
export const LOAN_STAGES = ["Apply", "Documents", "Quality check", "Eligibility", "Sanction"];

const DARK = { sky: "#0d352e", steps: "#0a2a25" };
const DONE = { sky: "#a3c6b6", steps: "#7fab99" };
const LIT = { sky: "#f2c48d", steps: "#dca263" };
/** Once every stage is reached the light builds from the first arch to the last. */
const DAWN = [DARK, { sky: "#2c6355", steps: "#214f44" }, { sky: "#5f9282", steps: "#477a6b" }, DONE, LIT];

function Arch({ sky, steps, open, short }: { sky: string; steps: string; open: boolean; short: boolean }) {
  const h = short ? 175 : 270;
  const floor = h - 29;
  return (
    <svg aria-hidden="true" viewBox={`0 0 200 ${h}`} className="-mb-px block h-auto w-[calc(100%+1px)]">
      <path fill="#1b5548" d={`M0 0h200v${h}H0z`} />
      <path fill="#2a6a5b" d="M0 0h200v20H0zM0 34h200v2H0z" />
      <path fill="#0f3a32" d="M0 20h200v5H0z" />
      <path fill="#2f7262" d={`M34 ${floor}V118a66 66 0 0 1 132 0v${floor - 118}z`} />
      <path fill="#0c312a" d={`M44 ${floor}V118a56 56 0 0 1 112 0v${floor - 118}z`} />
      <path fill={sky} d={`M58 ${floor}V120a49 49 0 0 1 98 0v${floor - 120}z`} />
      {[0, 1, 2, 3, 4].map((k) => <rect key={k} x={65 + k * 6} y={floor - 9 - k * 9} width={84 - k * 12} height="9" fill={steps} opacity={1 - k * 0.12} />)}
      <path fill="#246052" d={`M0 60h15v${floor - 60}H0z`} />
      <path fill="#17493e" d={`M185 60h15v${floor - 60}h-15z`} />
      <path fill="#357868" d="M0 52h20v9H0z" />
      <path fill="#2a6a5b" d="M180 52h20v9h-20z" />
      <path fill="#0b2e28" d={`M0 ${floor}h200v29H0z`} />
      {open && <path fill={sky} opacity=".55" d={`M58 ${floor}h98l-28 29H14z`} />}
    </svg>
  );
}

/**
 * A colonnade with one arch per loan stage. `stage` is how many stages the application has reached (1 to 5):
 * finished arches are pale, the current one is lit and the rest stay dark.
 */
export function Arches({ stage = 5, notes, short = false, labels = true, className }: { stage?: number; notes?: string[]; short?: boolean; labels?: boolean; className?: string }) {
  const last = LOAN_STAGES.length;
  return (
    <ol aria-label="Loan stages" className={cn("grid grid-cols-5 overflow-hidden bg-deep text-white", labels && "pb-5", className)}>
      {LOAN_STAGES.map((label, i) => {
        const reached = i < stage;
        const current = i === stage - 1;
        const colours = stage >= last ? DAWN[i] : current ? LIT : reached ? DONE : DARK;
        return (
          <li key={label} aria-current={current && stage < last ? "step" : undefined} className="min-w-0">
            <Arch {...colours} open={reached} short={short} />
            <div className={labels ? "px-1 pt-3.5 text-center text-[13px] leading-tight sm:text-base lg:text-lg" : "sr-only"}>
              <span className={cn("font-semibold", !reached && "text-sage")}>{label}</span>
              {notes && <span className="block pt-1 text-[13px] text-sage lg:text-[15px]">{notes[i]}</span>}
            </div>
          </li>
        );
      })}
    </ol>
  );
}
