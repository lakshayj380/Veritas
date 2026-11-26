import clsx from "clsx";
import { useLenis } from "lenis/react";
import { Loader2, X } from "./icons";
import { useEffect, useId, useRef, type ButtonHTMLAttributes, type ReactNode } from "react";
import { createPortal } from "react-dom";
import { CATEGORY_STYLE, OUTCOME_META, STATE_META, categoryOf, prettyType } from "../lib/entities";

const TONES: Record<string, string> = {
  slate: "bg-white/[0.04] text-fg2 ring-white/10",
  blue: "bg-sky-400/10 text-sky-200 ring-sky-400/25",
  amber: "bg-amber-400/10 text-amber-200 ring-amber-400/25",
  violet: "bg-violet-400/10 text-violet-200 ring-violet-400/25",
  emerald: "bg-emerald-400/10 text-emerald-200 ring-emerald-400/25",
  rose: "bg-rose-400/10 text-rose-200 ring-rose-400/25",
  cyan: "bg-cyan-400/10 text-cyan-200 ring-cyan-400/25",
  brand: "bg-brand-400/10 text-brand-200 ring-brand-400/25",
};

export function dotTone(t: string) {
  return { slate: "bg-subtle", blue: "bg-sky-400", amber: "bg-amber-400", violet: "bg-violet-400", emerald: "bg-emerald-400",
    rose: "bg-rose-400", cyan: "bg-cyan-400", brand: "bg-brand-400" }[t] ?? "bg-subtle";
}

export function Badge({ tone = "slate", children, className, dot }: { tone?: string; children: ReactNode; className?: string; dot?: boolean }) {
  return (
    <span className={clsx("inline-flex items-center gap-1.5 whitespace-nowrap rounded-md px-2 py-0.5 text-[11.5px] font-medium ring-1 ring-inset", TONES[tone], className)}>
      {dot && <span className={clsx("h-1.5 w-1.5 rounded-full", dotTone(tone))} />}
      {children}
    </span>
  );
}

export function StateBadge({ state }: { state: string }) {
  const m = STATE_META[state] ?? { label: state };
  const busy = state === "PROCESSING" || state === "PROTECTING" || state === "RECEIVED";
  return <span className="inline-flex items-center gap-1.5 text-xs font-medium text-fg2">
    {busy && <Loader2 aria-hidden="true" className="h-3 w-3 animate-spin" />}{m.label}
  </span>;
}

export function OutcomeBadge({ outcome }: { outcome: string | null | undefined }) {
  const label = outcome ? (OUTCOME_META[outcome]?.label ?? outcome) : "Not verified";
  return <span className="text-xs font-medium text-fg2">{label}</span>;
}

export function EntityChip({ type, category }: { type: string; category?: string }) {
  const c = CATEGORY_STYLE[categoryOf(type, category)];
  return (
    <span className={clsx("inline-flex items-center gap-1.5 whitespace-nowrap text-xs font-medium", c.text)}>
      <span className={clsx("h-2 w-2 rounded-[3px]", c.dot)} />
      {prettyType(type)}
    </span>
  );
}

export function Card({ children, className, title, action, subtitle, padded = true, kicker }: {
  children: ReactNode; className?: string; title?: ReactNode; action?: ReactNode; subtitle?: ReactNode; padded?: boolean; kicker?: string;
}) {
  return (
    <section className={clsx("ui-card relative min-w-0 rounded-2xl border border-line bg-surface/80 shadow-card backdrop-blur-sm", className)}>
      {(title || action || kicker) && (
        <header className="flex items-start justify-between gap-4 border-b border-line px-5 py-4">
          <div className="min-w-0">
            {kicker && <div className="kicker mb-1.5">{kicker}</div>}
            {title && <h3 className="text-[14px] font-semibold tracking-tight text-fg">{title}</h3>}
            {subtitle && <p className="mt-1 text-xs leading-relaxed text-muted">{subtitle}</p>}
          </div>
          {action}
        </header>
      )}
      <div className={padded ? "p-5" : ""}>{children}</div>
    </section>
  );
}

type Variant = "primary" | "secondary" | "ghost" | "danger" | "success";

export function Button({ variant = "secondary", size = "md", loading, disabled, children, className, ...rest }:
  ButtonHTMLAttributes<HTMLButtonElement> & { variant?: Variant; size?: "sm" | "md" | "lg"; loading?: boolean }) {
  const v = {
    primary: "ui-button-primary shadow-[inset_0_1px_0_rgba(255,255,255,0.18)]",
    secondary: "ui-button-secondary ring-1 ring-inset ring-line-strong",
    ghost: "text-fg2 hover:bg-white/[0.06] hover:text-fg disabled:text-subtle",
    danger: "bg-rose-500/90 text-white hover:bg-rose-500 disabled:bg-rose-500/40",
    success: "ui-button-success",
  }[variant];
  const s = { sm: "h-8 px-3 text-xs", md: "h-9 px-3.5 text-[13px]", lg: "h-11 px-5 text-sm" }[size];
  return (
    <button
      className={clsx("inline-flex items-center justify-center gap-2 whitespace-nowrap rounded-lg font-medium transition duration-150 disabled:cursor-not-allowed", s, v, className)}
      disabled={loading || disabled}
      type="button"
      {...rest}
    >
      {loading && <Loader2 className="h-4 w-4 animate-spin" />}
      {children}
    </button>
  );
}

export function PageHeader({ title, description, actions, eyebrow }: { title: ReactNode; description?: ReactNode; actions?: ReactNode; eyebrow?: ReactNode }) {
  return (
    <div className="mb-7 flex animate-fadeUp flex-wrap items-end justify-between gap-4">
      <div className="min-w-0">
        {eyebrow && <div className="kicker mb-2 text-brand-300/90">{eyebrow}</div>}
        <h1 className="break-words text-[22px] font-semibold tracking-tight text-fg">{title}</h1>
        {description && <p className="mt-1.5 max-w-3xl text-[13.5px] leading-relaxed text-muted">{description}</p>}
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
    </div>
  );
}

export function Stat({ label, value, hint, icon, tone = "brand", index }: { label: string; value: ReactNode; hint?: ReactNode; icon?: ReactNode; tone?: string; index?: string }) {
  return (
    <div className="group relative overflow-hidden rounded-2xl border border-line bg-surface/80 p-5 shadow-card transition hover:border-line-strong">
      <div className="pointer-events-none absolute -right-10 -top-10 h-28 w-28 rounded-full bg-brand-500/[0.07] blur-2xl transition group-hover:bg-brand-500/[0.12]" />
      <div className="flex items-center justify-between">
        <span className="kicker">{index ? `${index} · ` : ""}{label}</span>
        {icon && <span className={clsx("rounded-lg p-1.5 ring-1 ring-inset", TONES[tone])}>{icon}</span>}
      </div>
      <div className="mt-3 text-[28px] font-semibold tabular-nums tracking-tight text-fg">{value}</div>
      {hint && <div className="mt-1 text-xs text-muted">{hint}</div>}
    </div>
  );
}

export function ScoreBar({ value }: { value: number }) {
  const tone = value >= 0.85 ? "bg-emerald-400" : value >= 0.5 ? "bg-amber-400" : "bg-subtle";
  return (
    <div className="flex items-center gap-2">
      <div className="h-1 w-14 overflow-hidden rounded-full bg-white/[0.06]">
        <div className={clsx("h-full rounded-full", tone)} style={{ width: `${Math.round(value * 100)}%` }} />
      </div>
      <span className="font-mono text-[11px] tabular-nums text-fg2">{value.toFixed(2)}</span>
    </div>
  );
}

export function Tabs<T extends string>({ tabs, value, onChange }: { tabs: { key: T; label: ReactNode; count?: number }[]; value: T; onChange: (k: T) => void }) {
  return (
    <div className="flex gap-1 overflow-x-auto border-b border-line">
      {tabs.map((t) => (
        <button
          key={t.key}
          onClick={() => onChange(t.key)}
          aria-pressed={value === t.key}
          className={clsx("ui-tab -mb-px flex items-center gap-2 whitespace-nowrap border-b-2 px-3 py-2.5 text-[13px] font-medium transition",
            value === t.key ? "border-brand-400 text-fg" : "border-transparent text-muted hover:text-fg")}
        >
          {t.label}
          {t.count !== undefined && (
            <span className={clsx("rounded-full px-1.5 font-mono text-[10.5px] tabular-nums", value === t.key ? "bg-brand-400/15 text-brand-200" : "bg-white/[0.05] text-muted")}>
              {t.count}
            </span>
          )}
        </button>
      ))}
    </div>
  );
}

export function Segmented<T extends string>({ options, value, onChange }: { options: { key: T; label: ReactNode }[]; value: T; onChange: (k: T) => void }) {
  return (
    <div className="inline-flex rounded-lg bg-white/[0.04] p-0.5 ring-1 ring-inset ring-white/[0.06]">
      {options.map((o) => (
        <button key={o.key} onClick={() => onChange(o.key)} aria-pressed={value === o.key}
          className={clsx("ui-segment rounded-md px-2.5 py-1 text-xs font-medium transition", value === o.key ? "bg-brand-500/20 text-brand-100 ring-1 ring-inset ring-brand-400/30" : "text-muted hover:text-fg")}>
          {o.label}
        </button>
      ))}
    </div>
  );
}

export function Empty({ icon, title, children }: { icon?: ReactNode; title: string; children?: ReactNode }) {
  return (
    <div className="flex flex-col items-center justify-center px-6 py-14 text-center">
      {icon && <div className="mb-3 rounded-xl bg-white/[0.04] p-3 text-subtle ring-1 ring-inset ring-white/[0.06]">{icon}</div>}
      <div className="text-sm font-medium text-fg">{title}</div>
      {children && <div className="mt-1 max-w-sm text-[13px] text-muted">{children}</div>}
    </div>
  );
}

export function Modal({ open, onClose, title, children, footer, width = "max-w-lg" }: {
  open: boolean; onClose: () => void; title: ReactNode; children: ReactNode; footer?: ReactNode; width?: string;
}) {
  const titleId = useId();
  const lenis = useLenis();
  const panel = useRef<HTMLDivElement>(null);
  const close = useRef(onClose);
  close.current = onClose;
  useEffect(() => {
    if (open) lenis?.scrollTo(window.scrollY, { immediate: true });
  }, [open, lenis]);
  useEffect(() => {
    if (!open) return;
    const previous = document.activeElement as HTMLElement | null;
    const overflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    const focusable = () => Array.from(panel.current?.querySelectorAll<HTMLElement>(
      'button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), a[href], [tabindex="0"]') ?? []);
    const target = panel.current?.querySelector<HTMLElement>("[autofocus], input") ?? focusable()[0];
    target?.focus();
    const h = (e: KeyboardEvent) => {
      if (e.key === "Escape") close.current();
      if (e.key !== "Tab") return;
      const elements = focusable();
      const first = elements[0], last = elements[elements.length - 1];
      if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last?.focus(); }
      if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first?.focus(); }
    };
    window.addEventListener("keydown", h);
    return () => {
      window.removeEventListener("keydown", h);
      document.body.style.overflow = overflow;
      previous?.focus();
    };
  }, [open]);
  if (!open) return null;
  return createPortal(
    <div data-lenis-prevent className="fixed inset-0 z-50 flex items-center justify-center overflow-y-auto bg-black/60 p-4 backdrop-blur-sm" onMouseDown={onClose}>
      <div ref={panel} role="dialog" aria-modal="true" aria-labelledby={titleId} className={clsx("my-auto max-h-[calc(100dvh-2rem)] w-full overflow-y-auto rounded-2xl border border-line-strong bg-raised shadow-pop", width)} onMouseDown={(e) => e.stopPropagation()}>
        <div className="flex items-center justify-between border-b border-line px-5 py-4">
          <h2 id={titleId} className="text-sm font-semibold text-fg">{title}</h2>
          <button onClick={onClose} className="rounded-md p-1 text-subtle hover:bg-white/[0.06] hover:text-fg" aria-label="Close">
            <X className="h-4 w-4" />
          </button>
        </div>
        <div className="px-5 py-4 text-fg2">{children}</div>
        {footer && <div className="flex justify-end gap-2 border-t border-line px-5 py-3.5">{footer}</div>}
      </div>
    </div>, document.body
  );
}

export function Field({ label, children, hint }: { label: string; children: ReactNode; hint?: ReactNode }) {
  return (
    <label className="block">
      <span className="mb-1.5 block text-xs font-medium text-fg2">{label}</span>
      {children}
      {hint && <span className="mt-1.5 block text-xs text-subtle">{hint}</span>}
    </label>
  );
}

export const inputCls =
  "ui-input block w-full rounded-lg border-0 bg-white/[0.03] px-3 py-2 text-[13.5px] text-fg ring-1 ring-inset ring-white/10 placeholder:text-subtle transition focus:bg-white/[0.05] focus:ring-2 focus:ring-brand-400/70 outline-none";

export function Alert({ tone = "rose", children }: { tone?: "rose" | "amber" | "emerald" | "blue"; children: ReactNode }) {
  const c = {
    rose: "bg-rose-400/[0.08] text-rose-100 ring-rose-400/25",
    amber: "bg-amber-400/[0.08] text-amber-100 ring-amber-400/25",
    emerald: "bg-emerald-400/[0.08] text-emerald-100 ring-emerald-400/25",
    blue: "bg-brand-400/[0.08] text-brand-100 ring-brand-400/25",
  }[tone];
  return <div role={tone === "rose" ? "alert" : "status"} className={clsx("rounded-xl px-4 py-3 text-[13px] leading-relaxed ring-1 ring-inset", c)}>{children}</div>;
}

export function Spinner({ label }: { label?: string }) {
  return (
    <div role="status" className="flex items-center justify-center gap-2 py-16 text-sm text-muted">
      <Loader2 aria-hidden="true" className="h-4 w-4 animate-spin text-brand-300" /> {label ?? "Loading"}
    </div>
  );
}

export function Mono({ children, className, title }: { children: ReactNode; className?: string; title?: string }) {
  return <span title={title} className={clsx("font-mono text-[12px] text-fg2", className)}>{children}</span>;
}

export function Th({ children, className }: { children?: ReactNode; className?: string }) {
  return <th className={clsx("px-3 py-2.5 text-left font-mono text-[10.5px] font-medium uppercase tracking-[0.12em] text-subtle first:pl-5 last:pr-5", className)}>{children}</th>;
}
