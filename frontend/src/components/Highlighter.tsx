import clsx from "clsx";
import { CATEGORY_STYLE, categoryOf, prettyType } from "../lib/entities";

export interface Mark {
  start: number;
  end: number;
  type: string;
  category?: string;
  id?: string;
  title?: string;
  state?: "pending" | "confirmed" | "rejected" | "auto" | "suggest";
}

/** Renders text with non-overlapping highlighted spans. */
export function Highlighter({ text, marks, onMarkClick, activeId, className }: {
  text: string; marks: Mark[]; onMarkClick?: (m: Mark) => void; activeId?: string | null; className?: string;
}) {
  const sorted = [...marks].filter((m) => m.end > m.start).sort((a, b) => a.start - b.start);
  const parts: JSX.Element[] = [];
  let pos = 0;
  sorted.forEach((m, i) => {
    if (m.start < pos) return;
    if (m.start > pos) parts.push(<span key={`t${i}`}>{text.slice(pos, m.start)}</span>);
    const c = CATEGORY_STYLE[categoryOf(m.type, m.category)];
    parts.push(
      <mark
        key={`m${i}`}
        title={m.title ?? prettyType(m.type)}
        onClick={onMarkClick ? () => onMarkClick(m) : undefined}
        className={clsx(
          "rounded-[3px] px-0.5 py-px text-inherit ring-1 ring-inset",
          c.mark,
          onMarkClick && "cursor-pointer hover:brightness-125",
          m.state === "pending" && "outline outline-2 outline-offset-1 outline-amber-400",
          m.state === "rejected" && "bg-transparent line-through decoration-slate-400 ring-white/10",
          m.state === "suggest" && "bg-transparent ring-dashed",
          activeId && m.id === activeId && "outline outline-2 outline-offset-1 outline-brand-500",
        )}
      >
        {text.slice(m.start, m.end)}
      </mark>,
    );
    pos = m.end;
  });
  if (pos < text.length) parts.push(<span key="tail">{text.slice(pos)}</span>);
  return <div className={clsx("whitespace-pre-wrap break-words font-mono text-[13px] leading-6 text-fg", className)}>{parts}</div>;
}

export function Legend({ categories }: { categories: string[] }) {
  const uniq = Array.from(new Set(categories));
  return (
    <div className="flex flex-wrap gap-x-4 gap-y-1.5">
      {uniq.map((c) => (
        <span key={c} className="inline-flex items-center gap-1.5 text-xs text-fg2">
          <span className={clsx("h-2.5 w-2.5 rounded-sm", CATEGORY_STYLE[c]?.dot ?? "bg-subtle")} />
          {CATEGORY_STYLE[c]?.label ?? c}
        </span>
      ))}
    </div>
  );
}
