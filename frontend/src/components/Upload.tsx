import clsx from "clsx";
import { CheckCircle2, FileUp, Loader2, UploadCloud, XCircle } from "./icons";
import { createContext, useContext, useRef, useState, type ReactNode } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api } from "../lib/api";
import { bytes } from "../lib/format";
import { Alert, Button, Field, inputCls } from "./ui";

export const AUDIENCES = [
  { key: "research", label: "Research team", hint: "Realistic fake names, shifted dates. Timelines stay usable." },
  { key: "public", label: "Publication", hint: "Identifiers removed. Dates reduced to the year." },
  { key: "internal", label: "Internal colleagues", hint: "Values masked for display. Dates kept." },
];
const ACCEPT = ".pdf,.png,.jpg,.jpeg,.tif,.tiff,.webp,.txt,.csv,.tsv,.xlsx,.json,.hl7";
interface Item { key: string; file: File; status: "waiting" | "uploading" | "done" | "error"; id?: string; error?: string }

function useQueueState() {
  const uploading = useRef(false);
  const [items, setItems] = useState<Item[]>([]);
  const [policy, setPolicy] = useState("research");
  const [purpose, setPurpose] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  return { uploading, items, setItems, policy, setPolicy, purpose, setPurpose, busy, setBusy, error, setError };
}

const UploadQueue = createContext<ReturnType<typeof useQueueState> | null>(null);
export function useUploadQueue() {
  const queue = useContext(UploadQueue);
  if (!queue) throw new Error("UploadQueueProvider missing");
  return queue;
}

/** Keep File objects through overview polling and navigation; reset on sign-out. */
export function UploadQueueProvider({ children }: { children: ReactNode }) {
  return <UploadQueue.Provider value={useQueueState()}>{children}</UploadQueue.Provider>;
}

export function Uploader({ onUploaded, compact = false }: { onUploaded?: () => void; compact?: boolean }) {
  const nav = useNavigate();
  const input = useRef<HTMLInputElement>(null);
  const [over, setOver] = useState(false);
  const queue = useContext(UploadQueue);
  if (!queue) throw new Error("UploadQueueProvider missing");
  const { uploading, items, setItems, policy, setPolicy, purpose, setPurpose, busy, setBusy, error, setError } = queue;

  const add = (files: FileList | null) => {
    if (!files || uploading.current) return;
    const accepted: Item[] = [];
    const rejected: string[] = [];
    for (const file of Array.from(files)) {
      const ext = "." + file.name.split(".").pop()?.toLowerCase();
      if (!ACCEPT.split(",").includes(ext)) rejected.push(`${file.name}: unsupported file type.`);
      else if (!file.size) rejected.push(`${file.name}: the file is empty.`);
      else accepted.push({ key: crypto.randomUUID(), file, status: "waiting" });
    }
    setError(rejected.join(" "));
    setItems((cur) => [...cur.filter((i) => i.status !== "done"), ...accepted]);
  };
  const update = (key: string, patch: Partial<Item>) => setItems((cur) => cur.map((i) => i.key === key ? { ...i, ...patch } : i));
  const queued = items.filter((i) => i.status === "waiting");

  const start = async () => {
    if (uploading.current || !queued.length) return;
    uploading.current = true;
    setBusy(true);
    const created: string[] = [];
    try {
      for (const item of queued) {
        update(item.key, { status: "uploading" });
        const fd = new FormData();
        fd.append("file", item.file);
        fd.append("policy", policy);
        fd.append("purpose", purpose.trim() || AUDIENCES.find((a) => a.key === policy)!.label);
        try {
          const r = await api.upload<{ id: string }>("/api/documents", fd);
          update(item.key, { status: "done", id: r.id, error: undefined });
          created.push(r.id);
          if (created.length === 1) nav(`/playground?document=${encodeURIComponent(r.id)}`);
        } catch (e) {
          update(item.key, { status: "error", error: e instanceof Error ? e.message : "Upload failed" });
        }
      }
      onUploaded?.();

    } finally {
      uploading.current = false;
      setBusy(false);
    }
  };

  return (
    <div>
      <button type="button" disabled={busy} data-dragging={over} onClick={() => input.current?.click()}
        onDragOver={(e) => { e.preventDefault(); if (!busy) setOver(true); }}
        onDragLeave={() => setOver(false)}
        onDrop={(e) => { e.preventDefault(); setOver(false); add(e.dataTransfer.files); }}
        className={clsx("upload-dropzone group flex w-full flex-col items-center justify-center rounded-2xl border border-dashed text-center transition disabled:cursor-wait disabled:opacity-60",
          compact ? "px-4 py-7" : "px-6 py-12",
          over ? "border-brand-400 bg-brand-500/[0.08]" : "border-line-strong bg-white/[0.015] hover:border-brand-400/50 hover:bg-white/[0.03]")}>
        <span className="rounded-xl bg-brand-500/10 p-3 text-brand-300 ring-1 ring-inset ring-brand-400/25"><UploadCloud className="h-6 w-6" /></span>
        <span className="mt-3 text-[14px] font-medium text-fg">Drop medical records here, or click to browse</span>
        <span className="mt-1 text-xs text-muted">PDF, scans and photos, text, CSV / Excel, FHIR JSON, HL7</span>
      </button>
      <input ref={input} type="file" multiple className="hidden" disabled={busy} aria-label="Medical records" accept={ACCEPT}
        onChange={(e) => { add(e.target.files); e.target.value = ""; }} />
      {error && <div className="mt-3"><Alert>{error}</Alert></div>}
      {items.length > 0 && (
        <div className="mt-4 space-y-4" aria-live="polite">
          <ul className="divide-y divide-line overflow-hidden rounded-xl border border-line">
            {items.map((i) => (
              <li key={i.key} className="flex flex-wrap items-center gap-2 px-4 py-2.5 text-[13px]">
                <FileUp className="h-4 w-4 shrink-0 text-subtle" />
                <span className="min-w-0 flex-1 truncate text-fg">{i.file.name}</span>
                <span className="font-mono text-[11px] text-subtle">{bytes(i.file.size)}</span>
                {i.status === "uploading" && <Loader2 aria-label="Uploading" className="h-4 w-4 animate-spin text-brand-300" />}
                {i.status === "done" && <Link to={`/playground?document=${encodeURIComponent(i.id ?? "")}`} className="flex items-center gap-1 text-xs text-emerald-300"><CheckCircle2 className="h-4 w-4" /> Open record</Link>}
                {i.status === "error" && <><span className="flex w-full items-start gap-1 break-words text-xs text-rose-300"><XCircle className="h-4 w-4 shrink-0" />{i.error}</span><button type="button" disabled={busy} onClick={() => update(i.key, { status: "waiting", error: undefined })} className="text-xs text-brand-300">Retry</button></>}
                {i.status !== "uploading" && i.status !== "done" && <button type="button" disabled={busy} aria-label={`Remove ${i.file.name}`} onClick={() => setItems((cur) => cur.filter((x) => x.key !== i.key))} className="text-xs text-subtle hover:text-fg disabled:opacity-50">Remove</button>}
              </li>
            ))}
          </ul>
          {(queued.length > 0 || busy) && <>
            <fieldset disabled={busy}>
              <legend className="mb-2 text-xs font-medium text-fg2">Who will receive the protected file?</legend>
              <div className={clsx("grid gap-2", compact ? "grid-cols-1" : "sm:grid-cols-3")}>
                {AUDIENCES.map((a) => (
                  <label key={a.key} className={clsx("cursor-pointer rounded-xl border px-3.5 py-3 transition", policy === a.key ? "border-brand-400/60 bg-brand-500/[0.08]" : "border-line hover:border-line-strong")}>
                    <span className="flex items-center gap-2 text-[13px] font-medium text-fg"><input type="radio" name={compact ? "audience-compact" : "audience"} value={a.key} checked={policy === a.key} onChange={() => setPolicy(a.key)} className="accent-indigo-400" />{a.label}</span>
                    <span className="mt-1 block pl-[22px] text-xs leading-relaxed text-muted">{a.hint}</span>
                  </label>
                ))}
              </div>
            </fieldset>
            <Field label="Purpose (optional)"><input className={inputCls} disabled={busy} placeholder="e.g. Diabetes outcomes study" value={purpose} onChange={(e) => setPurpose(e.target.value)} maxLength={300} /></Field>
            <Button variant="primary" className="w-full" onClick={start} loading={busy}><UploadCloud className="h-4 w-4" />{busy ? "Uploading records…" : `Protect ${queued.length} file${queued.length === 1 ? "" : "s"}`}</Button>
            <p className="text-center text-[11.5px] text-subtle">Files are encrypted on arrival. Each protected file is checked before release.</p>
          </>}
        </div>
      )}
    </div>
  );
}
