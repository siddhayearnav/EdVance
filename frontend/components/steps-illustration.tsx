import { useId } from "react";

/** The isometric "steps" illustration from the Figma design (login panel and dashboard hero). */
export function StepsIllustration({ className }: { className?: string }) {
  const id = useId().replace(/:/g, "");
  const mesh = `mesh-${id}`, fade = `fade-${id}`, gridFade = `grid-fade-${id}`, face = `step-face-${id}`;
  return (
    <svg aria-hidden="true" className={className} viewBox="0 0 480 250" fill="none">
      <defs>
        <pattern id={mesh} width="22" height="22" patternUnits="userSpaceOnUse"><path d="M22 0H0v22" stroke="#b9c5d3" strokeOpacity=".18" /></pattern>
        <radialGradient id={fade}><stop stopColor="white" /><stop offset="1" stopColor="white" stopOpacity="0" /></radialGradient>
        <mask id={gridFade}><ellipse cx="260" cy="132" rx="237" ry="154" fill={`url(#${fade})`} /></mask>
        <linearGradient id={face} x1="120" y1="20" x2="315" y2="250" gradientUnits="userSpaceOnUse"><stop stopColor="#879cb7" /><stop offset="1" stopColor="#3f536c" /></linearGradient>
      </defs>
      <path d="M0 0h480v250H0z" fill={`url(#${mesh})`} mask={`url(#${gridFade})`} />
      <g stroke="#a8b8cb" strokeOpacity=".3" strokeDasharray="4 5">
        <ellipse cx="270" cy="159" rx="179" ry="70" transform="rotate(-14 270 159)" />
        <ellipse cx="272" cy="155" rx="130" ry="53" transform="rotate(-14 272 155)" />
      </g>
      <g stroke="#92a6bd" strokeWidth="1" strokeLinejoin="round">
        <path d="m122 185 45-24 65 31-45 25z" fill="#7289a3" /><path d="m122 185 65 32v26l-65-32z" fill={`url(#${face})`} /><path d="m187 217 45-25v26l-45 25z" fill="#33465d" />
        <path d="m185 141 45-24 65 31-45 25z" fill="#8197b0" /><path d="m185 141 65 32v58l-65-32z" fill={`url(#${face})`} /><path d="m250 173 45-25v58l-45 25z" fill="#33465d" />
        <path d="m248 96 45-24 65 31-45 25z" fill="#91a6be" /><path d="m248 96 65 32v91l-65-32z" fill={`url(#${face})`} /><path d="m313 128 45-25v91l-45 25z" fill="#33465d" />
      </g>
      <path d="m313 50 45-24 65 31-45 25z" fill="#dfc491" stroke="#ecd5a9" /><path d="m313 50 65 32v125l-65-32z" fill="#b89b69" stroke="#dfc491" /><path d="m378 82 45-25v125l-45 25z" fill="#8e734d" stroke="#dfc491" />
      <path d="m348 51 9 4 19-10m-8-3 8 3-1 5" stroke="#4d3c26" strokeWidth="2.3" strokeLinecap="round" strokeLinejoin="round" />
      <path d="M117 72v18m-9-9h18m103-49v14m-7-7h14m211 79v14m-7-7h14" stroke="#a8b8cb" strokeWidth="1.4" strokeLinecap="round" />
      <circle cx="164" cy="111" r="3" fill="var(--brass)" /><circle cx="400" cy="19" r="2.5" fill="#a8b8cb" /><circle cx="86" cy="142" r="2" fill="#a8b8cb" />
    </svg>
  );
}
