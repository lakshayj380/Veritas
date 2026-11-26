import type { ReactNode } from "react";

/** The control keeps its accessible label; this is the visual hover/focus hint. */
export function Tooltip({ label, children, align = "center", hoverOnly = false }: { label: string; children: ReactNode; align?: "center" | "end"; hoverOnly?: boolean }) {
  return <span className={`tooltip-wrap tooltip-${align}${hoverOnly ? " tooltip-hover-only" : ""}`}>
    {children}
    <span className="tooltip-bubble" aria-hidden="true">{label}</span>
  </span>;
}
