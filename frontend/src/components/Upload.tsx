import clsx from "clsx";
import { ArrowRight, CheckCircle2, Files, FileUp, Loader2, UploadCloud, X, XCircle } from "./icons";
import { FolderOpen } from "lucide-react";
import { createContext, useCallback, useContext, useEffect, useId, useRef, useState, type ReactNode } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api, ApiError } from "../lib/api";
import { bytes } from "../lib/format";
import { processFolderRecord } from "../lib/folder-workflow";
import { reviewPollDelay } from "../lib/bulk-review";
import type { DocDetail, Finding } from "../lib/types";
import { Alert, Button, Field, inputCls } from "./ui";
import { useAuth } from "../lib/auth";
import { useStepUp } from "./StepUp";

export const AUDIENCES = [
  { key: "research", label: "Research team", hint: "Realistic fake names, shifted dates. Timelines stay usable." },
  { key: "public", label: "Publication", hint: "Identifiers removed. Dates reduced to the year." },
  { key: "internal", label: "Internal colleagues", hint: "Values masked for display. Dates kept." },
];
const ACCEPT = ".pdf,.png,.jpg,.jpeg,.tif,.tiff,.webp,.txt,.csv,.tsv,.xlsx,.json,.hl7";
interface Item { key: string; file: File; fromFolder: boolean; status: "waiting" | "uploading" | "done" | "error"; id?: string; error?: string; automation?: "pending" | "done" | "attention"; automationReason?: string }
export interface FolderRecord { id: string; path: string }
interface FolderAutomation { running: boolean; stopping: boolean; total: number; completed: number; approved: number; attention: number; current: string; message: string }

function useQueueState(storageKey: string) {
  const uploading = useRef(false);
  const [items, setItems] = useState<Item[]>([]);
  const [policy, setPolicy] = useState("research");
  const [purpose, setPurpose] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [folderSkipped, setFolderSkipped] = useState<string[]>([]);
  const [autoFolder, setAutoFolder] = useState(true);
  const [automation, setAutomation] = useState<FolderAutomation | null>(null);
  const stopAutomation = useRef(false);
  const [folderRecords, setFolderRecords] = useState<FolderRecord[]>(() => {
    try { const saved = JSON.parse(sessionStorage.getItem(storageKey) || "[]"); return Array.isArray(saved) ? saved.filter((r) => typeof r.id === "string" && typeof r.path === "string") : []; } catch { return []; }
  });
  const [folderStorageFailed, setFolderStorageFailed] = useState(false);
  const folderRecordsRef = useRef(folderRecords);
  const saveTimer = useRef<number | null>(null);
  folderRecordsRef.current = folderRecords;
  const persistFolderRecords = useCallback((report: boolean) => {
    try {
      if (folderRecordsRef.current.length) sessionStorage.setItem(storageKey, JSON.stringify(folderRecordsRef.current));
      else sessionStorage.removeItem(storageKey);
      if (report) setFolderStorageFailed(false);
    } catch { if (report) setFolderStorageFailed(true); }
  }, [storageKey]);
  useEffect(() => {
    if (saveTimer.current === null) saveTimer.current = window.setTimeout(() => { saveTimer.current = null; persistFolderRecords(true); }, 2000);
  }, [folderRecords, persistFolderRecords]);
  useEffect(() => {
    const flush = () => { if (saveTimer.current !== null) { window.clearTimeout(saveTimer.current); saveTimer.current = null; } persistFolderRecords(false); };
    window.addEventListener("pagehide", flush);
    return () => { window.removeEventListener("pagehide", flush); flush(); };
  }, [persistFolderRecords]);
  useEffect(() => () => { stopAutomation.current = true; }, []);
  return { uploading, items, setItems, policy, setPolicy, purpose, setPurpose, busy, setBusy, error, setError, folderSkipped, setFolderSkipped, folderRecords, setFolderRecords, folderStorageFailed, automation, setAutomation, stopAutomation, autoFolder, setAutoFolder };
}

const UploadQueue = createContext<ReturnType<typeof useQueueState> | null>(null);
export function useUploadQueue() {
  const queue = useContext(UploadQueue);
  if (!queue) throw new Error("UploadQueueProvider missing");
  return queue;
}

/** Keep File objects through overview polling and navigation; reset on sign-out. */
export function UploadQueueProvider({ children }: { children: ReactNode }) {
  const { me } = useAuth();
  const storageKey = `medshield-folder-records:${me?.tenant}:${me?.id}`;
  return <UploadQueue.Provider value={useQueueState(storageKey)}>{children}</UploadQueue.Provider>;
}

export function FolderAutomationProgress() {
  const { automation, setAutomation, stopAutomation, folderStorageFailed } = useUploadQueue();
  if (!automation) return null;
  return <div className="mb-5 rounded-2xl border border-line-strong bg-raised p-4 text-sm text-fg2 shadow-card" role="status">
    <div className="flex flex-wrap items-center justify-between gap-3">
      <div><strong className="text-fg">{automation.running ? "Processing folder" : "Folder processing"}</strong><p className="mt-1">{automation.completed} of {automation.total} finished · {automation.approved} approved · {automation.attention} need attention</p></div>
      {automation.running ? <Button size="sm" disabled={automation.stopping} onClick={() => { stopAutomation.current = true; setAutomation((current) => current && { ...current, stopping: true }); }}>{automation.stopping ? "Stopping…" : "Stop after current file"}</Button> : <Button size="sm" onClick={() => setAutomation(null)}>Dismiss</Button>}
    </div>
    <progress className="mt-3 h-2 w-full accent-brand-400" value={automation.completed} max={automation.total} aria-label="Folder processing progress" />
    {automation.running && <p className="mt-2 text-xs text-muted">{automation.current && `Working on ${automation.current}. `}Keep this tab open.</p>}
    {!automation.running && <p className="mt-2 text-xs text-muted">{automation.message}</p>}
    {folderStorageFailed && <p className="mt-2 text-xs text-amber-500">The browser could not save the folder list; export paths may be lost if this tab is closed or refreshed.</p>}
  </div>;
}

export function Uploader({ onUploaded, onFilesSelected, compact = false }: { onUploaded?: () => void; onFilesSelected?: () => void; compact?: boolean }) {
  const nav = useNavigate();
  const { can } = useAuth();
  const stepUp = useStepUp();
  const input = useRef<HTMLInputElement>(null);
  const folderInput = useRef<HTMLInputElement>(null);
  const browseArea = useRef<HTMLDivElement>(null);
  const browseButton = useRef<HTMLButtonElement>(null);
  const firstChoice = useRef<HTMLButtonElement>(null);
  const chooserId = useId();
  const folderListId = useId();
  const skippedListId = useId();
  const [over, setOver] = useState(false);
  const [choosing, setChoosing] = useState(false);
  const [preparing, setPreparing] = useState(false);
  const [showFolderFiles, setShowFolderFiles] = useState(false);
  const [showSkipped, setShowSkipped] = useState(false);
  useEffect(() => {
    if (!choosing) return;
    firstChoice.current?.focus();
    const closeOutside = (event: PointerEvent) => {
      if (!browseArea.current?.contains(event.target as Node)) setChoosing(false);
    };
    const closeOnEscape = (event: KeyboardEvent) => {
      if (event.key === "Escape") { event.preventDefault(); setChoosing(false); browseButton.current?.focus(); }
    };
    document.addEventListener("pointerdown", closeOutside);
    document.addEventListener("keydown", closeOnEscape);
    return () => { document.removeEventListener("pointerdown", closeOutside); document.removeEventListener("keydown", closeOnEscape); };
  }, [choosing]);
  const queue = useContext(UploadQueue);
  if (!queue) throw new Error("UploadQueueProvider missing");
  const { uploading, items, setItems, policy, setPolicy, purpose, setPurpose, busy, setBusy, error, setError, folderSkipped, setFolderSkipped, setFolderRecords, folderStorageFailed, setAutomation, stopAutomation, autoFolder, setAutoFolder } = queue;

  const add = (files: FileList | null, fromFolder = false) => {
    if (!files || uploading.current) return;
    const accepted: Item[] = [];
    const rejected: string[] = [];
    for (const file of Array.from(files)) {
      const ext = "." + file.name.split(".").pop()?.toLowerCase();
      const label = fromFolder ? file.webkitRelativePath || file.name : file.name;
      if (!ACCEPT.split(",").includes(ext)) rejected.push(`${label}: unsupported file type.`);
      else if (!file.size) rejected.push(`${label}: the file is empty.`);
      else accepted.push({ key: crypto.randomUUID(), file, fromFolder, status: "waiting" });
    }
    if (fromFolder) {
      setError("");
      setFolderSkipped((current) => [...current, ...rejected]);
      setShowSkipped(false);
      setShowFolderFiles(false);
    } else setError(rejected.join(" "));
    setItems((cur) => [...cur.filter((i) => i.status !== "done" || i.automation === "pending"), ...accepted]);
  };
  const update = (key: string, patch: Partial<Item>) => setItems((cur) => cur.map((i) => i.key === key ? { ...i, ...patch } : i));
  const queued = items.filter((i) => i.status === "waiting");
  const canAutomate = can("review") && can("approve");
  const resumable = canAutomate && autoFolder ? items.filter((i) => i.fromFolder && i.status === "done" && i.id && i.automation === "pending") : [];
  const workItems = items.filter((i) => i.status === "waiting" || (canAutomate && autoFolder && i.fromFolder && i.status === "done" && i.id && i.automation === "pending"));
  const folderItems = items.filter((item) => item.fromFolder);
  const individualItems = items.filter((item) => !item.fromFolder);
  const folderFailures = folderItems.filter((item) => item.status === "error").length;
  const renderItem = (i: Item) => (
    <li key={i.key} className="flex flex-wrap items-center gap-2 px-4 py-2.5 text-[13px]">
      <FileUp className="h-4 w-4 shrink-0 text-subtle" />
      <span className="min-w-0 flex-1 truncate text-fg" title={i.file.webkitRelativePath || i.file.name}>{i.file.webkitRelativePath || i.file.name}</span>
      <span className="font-mono text-[11px] text-subtle">{bytes(i.file.size)}</span>
      {i.status === "uploading" && <Loader2 aria-label="Uploading" className="h-4 w-4 animate-spin text-brand-300" />}
      {i.status === "done" && <Link to={`/playground?document=${encodeURIComponent(i.id ?? "")}`} className="flex items-center gap-1 text-xs text-emerald-300"><CheckCircle2 className="h-4 w-4" /> Open record</Link>}
      {i.automation === "attention" && <span className="w-full break-words text-xs text-amber-500">{i.automationReason}</span>}
      {i.status === "error" && <><span className="flex w-full items-start gap-1 break-words text-xs text-rose-300"><XCircle className="h-4 w-4 shrink-0" />{i.error}</span><button type="button" disabled={busy} onClick={() => update(i.key, { status: "waiting", error: undefined })} className="text-xs text-brand-300">Retry</button></>}
      {i.status !== "uploading" && i.status !== "done" && <button type="button" disabled={busy} aria-label={`Remove ${i.file.name}`} onClick={() => setItems((cur) => cur.filter((x) => x.key !== i.key))} className="text-xs text-subtle hover:text-fg disabled:opacity-50">Remove</button>}
    </li>
  );

  const start = async (batch: Item[], automate: boolean) => {
    if (uploading.current || !batch.length) return;
    uploading.current = true;
    setBusy(true);
    stopAutomation.current = false;
    const created: string[] = [];
    const folderCount = automate ? batch.filter((item) => item.fromFolder).length : 0;
    let completed = 0, approved = 0, attention = 0;
    let message = "";
    if (folderCount) setAutomation({ running: true, stopping: false, total: folderCount, completed: 0, approved: 0, attention: 0, current: "", message: "" });
    try {
      for (const item of batch) {
        if (folderCount && stopAutomation.current) { message = "Stopped after the current file. You can resume the remaining folder files."; break; }
        let id = item.id;
        if (automate && item.fromFolder) setAutomation((current) => current && { ...current, current: item.file.name });
        try {
          if (!id) {
            update(item.key, { status: "uploading" });
            const fd = new FormData();
            fd.append("file", item.file);
            fd.append("policy", policy);
            fd.append("purpose", purpose.trim() || AUDIENCES.find((a) => a.key === policy)!.label);
            const uploaded = await api.upload<{ id: string }>("/api/documents", fd);
            id = uploaded.id;
            update(item.key, { status: "done", id, error: undefined, automation: automate && item.fromFolder ? "pending" : undefined });
            if (item.file.webkitRelativePath) setFolderRecords((records) => [...records, { id: uploaded.id, path: item.file.webkitRelativePath }]);
            created.push(id);
            if (created.length === 1 && !automate) nav(`/playground?document=${encodeURIComponent(id)}`);
          }
          if (automate && item.fromFolder) {
            const result = await processFolderRecord(id, {
              document: (docId) => api.get<DocDetail>(`/api/documents/${encodeURIComponent(docId)}`),
              findings: async (docId) => (await api.get<{ findings: Finding[] }>(`/api/documents/${encodeURIComponent(docId)}/findings`)).findings,
              confirm: async (docId, version, findingIds) => {
                const response = await api.post<{ reprocessing: boolean }>(`/api/reviews/${encodeURIComponent(docId)}/confirm-all-checked`, { expected_version: version, expected_finding_ids: findingIds, note: "Automated folder review" });
                if (!response.reprocessing) throw new Error("The server did not start reprocessing.");
              },
              redact: async (docId, version, sha256) => { await api.post(`/api/reviews/${encodeURIComponent(docId)}/redact-flags-checked`, { expected_version: version, expected_sha256: sha256 }, { timeoutMs: 240_000 }); },
              approve: async (docId, version) => {
                const response = await api.post<{ version: number }>(`/api/documents/${encodeURIComponent(docId)}/approve-checked`, { expected_version: version, note: "Automated folder approval" });
                if (response.version !== version) throw new Error("The server returned an unexpected approved version.");
              },
              pause: (attempt) => new Promise((resolve) => window.setTimeout(resolve, reviewPollDelay(attempt))),
            });
            completed++;
            if (result.approved) { approved++; update(item.key, { automation: "done", automationReason: undefined }); }
            else { attention++; update(item.key, { automation: "attention", automationReason: result.reason }); }
            setAutomation((current) => current && { ...current, completed, approved, attention });
          }
        } catch (e) {
          const reason = e instanceof Error ? e.message : "Processing failed";
          const fatal = !(e instanceof ApiError) || [0, 401, 403, 405, 429].includes(e.status) || e.status >= 500;
          if (!id) update(item.key, { status: "error", error: reason });
          else if (automate && item.fromFolder) update(item.key, { automation: fatal ? "pending" : "attention", automationReason: reason });
          if (automate && item.fromFolder && !fatal) { completed++; attention++; setAutomation((current) => current && { ...current, completed, attention }); }
          if (fatal && folderCount) { message = `Paused: ${reason}. Check the record and resume the remaining files.`; break; }
        }
      }
      onUploaded?.();

    } finally {
      uploading.current = false;
      setBusy(false);
      if (folderCount) setAutomation((current) => current && { ...current, running: false, stopping: false, current: "", message: message || "Folder processing finished. Records needing attention remain available in Documents." });
    }
  };

  const prepare = async () => {
    if (busy || preparing || !workItems.length) return;
    const automate = canAutomate && autoFolder && workItems.some((item) => item.fromFolder);
    if (!automate) { await start(workItems, false); return; }
    setPreparing(true); setError("");
    try {
      const workspace = await api.get<{ stepup_required: boolean }>("/api/workspace");
      setPreparing(false);
      await stepUp.run(() => start(workItems, true), workspace.stepup_required);
    } catch (e) { setError(e instanceof Error ? e.message : "Could not start folder processing."); }
    finally { setPreparing(false); }
  };

  return (
    <div>
      {stepUp.modal}
      <div ref={browseArea} className="upload-browse-area">
      <button ref={browseButton} type="button" disabled={busy} data-dragging={over} aria-expanded={choosing} aria-controls={chooserId} onClick={() => setChoosing((open) => !open)}
        onDragOver={(e) => { e.preventDefault(); if (!busy) setOver(true); }}
        onDragLeave={() => setOver(false)}
        onDrop={(e) => { e.preventDefault(); setOver(false); setChoosing(false); add(e.dataTransfer.files); }}
        className={clsx("upload-dropzone group flex w-full flex-col items-center justify-center rounded-2xl border border-dashed text-center transition disabled:cursor-wait disabled:opacity-60",
          compact ? "px-4 py-7" : "px-6 py-12",
          over ? "border-brand-400 bg-brand-500/[0.08]" : "border-line-strong bg-white/[0.015] hover:border-brand-400/50 hover:bg-white/[0.03]")}>
        <span className="rounded-xl bg-brand-500/10 p-3 text-brand-300 ring-1 ring-inset ring-brand-400/25"><UploadCloud className="h-6 w-6" /></span>
        <span className="mt-3 text-[14px] font-medium text-fg">Drop medical records here, or browse files and folders</span>
        <span className="mt-1 text-xs text-muted">PDF, scans and photos, text, CSV / Excel, FHIR JSON, HL7</span>
      </button>
      {choosing && <div id={chooserId} className="upload-chooser" role="group" aria-label="Choose what to upload">
        <div className="upload-chooser-heading"><div><strong>Choose what to upload</strong><span>Select files or a folder</span></div><button type="button" className="upload-chooser-close" aria-label="Close upload choices" onClick={() => { setChoosing(false); browseButton.current?.focus(); }}><X size={16} /></button></div>
        <button ref={firstChoice} type="button" disabled={busy} className="upload-chooser-option" onClick={() => { setChoosing(false); input.current?.click(); }}><span className="upload-chooser-icon"><Files size={20} /></span><span className="upload-chooser-copy"><strong>Choose files</strong><span>Select one or more documents</span></span><ArrowRight className="upload-chooser-arrow" size={17} /></button>
        <button type="button" disabled={busy} className="upload-chooser-option" onClick={() => { setChoosing(false); folderInput.current?.click(); }}><span className="upload-chooser-icon"><FolderOpen size={20} /></span><span className="upload-chooser-copy"><strong>Choose folder</strong><span>Include files in subfolders</span></span><ArrowRight className="upload-chooser-arrow" size={17} /></button>
      </div>}
      </div>
      <input ref={input} type="file" multiple className="hidden" disabled={busy} aria-label="Medical records" accept={ACCEPT}
        onChange={(e) => { if (e.target.files?.length) { add(e.target.files); onFilesSelected?.(); } e.target.value = ""; }} />
      <input ref={folderInput} type="file" multiple className="hidden" disabled={busy} aria-label="Choose a folder of medical records" {...{ webkitdirectory: "" }}
        onChange={(e) => { if (e.target.files?.length) { add(e.target.files, true); onFilesSelected?.(); } e.target.value = ""; }} />
      {error && <div className="mt-3"><Alert>{error}</Alert></div>}
      {folderStorageFailed && <div className="mt-3"><Alert tone="amber">The browser could not save the folder list. Folder export paths may be lost if you refresh or close this tab.</Alert></div>}
      {folderSkipped.length > 0 && <div className="mt-3 rounded-xl border border-line bg-raised2/40 px-4 py-3 text-sm text-fg2" aria-live="polite">
        <div className="flex flex-wrap items-center justify-between gap-2"><span>{folderSkipped.length} folder file{folderSkipped.length === 1 ? "" : "s"} skipped: unsupported or empty.</span><button type="button" className="text-xs font-medium text-brand-300 hover:underline" aria-expanded={showSkipped} aria-controls={skippedListId} onClick={() => setShowSkipped((open) => !open)}>{showSkipped ? "Hide details" : "View details"}</button></div>
        {showSkipped && <ul id={skippedListId} className="mt-2 max-h-40 space-y-1 overflow-y-auto text-xs text-muted">{folderSkipped.map((reason, index) => <li key={index} className="break-all">{reason}</li>)}</ul>}
      </div>}
      {items.length > 0 && (
        <div className="mt-4 space-y-4" aria-live="polite">
          {individualItems.length > 0 && <ul className="divide-y divide-line overflow-hidden rounded-xl border border-line">{individualItems.map(renderItem)}</ul>}
          {folderItems.length > 0 && <div className="rounded-xl border border-line px-4 py-3 text-sm text-fg2">
            <div className="flex flex-wrap items-center justify-between gap-2"><span><strong className="font-medium text-fg">{folderItems.length} folder file{folderItems.length === 1 ? "" : "s"}</strong> selected{folderFailures > 0 && ` · ${folderFailures} failed to upload`}</span><button type="button" className="text-xs font-medium text-brand-300 hover:underline" aria-expanded={showFolderFiles} aria-controls={folderListId} onClick={() => setShowFolderFiles((open) => !open)}>{showFolderFiles ? "Hide files" : "View files"}</button></div>
            {showFolderFiles && <ul id={folderListId} className="mt-3 max-h-56 divide-y divide-line overflow-y-auto rounded-lg border border-line">{folderItems.map(renderItem)}</ul>}
          </div>}
          {(queued.length > 0 || resumable.length > 0 || busy) && <>
            <fieldset disabled={busy || preparing}>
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
            <Field label="Purpose (optional)"><input className={inputCls} disabled={busy || preparing} placeholder="e.g. Diabetes outcomes study" value={purpose} onChange={(e) => setPurpose(e.target.value)} maxLength={300} /></Field>
            {canAutomate && folderItems.some((item) => item.status === "waiting" || item.automation === "pending") && <label className="flex items-start gap-3 rounded-xl border border-line-strong p-3 text-sm text-fg2">
              <input type="checkbox" checked={autoFolder} disabled={busy || preparing} onChange={(event) => setAutoFolder(event.target.checked)} className="mt-1 accent-indigo-400" />
              <span><strong className="block text-fg">Automatically review and approve folder files</strong><span className="mt-1 block text-xs text-muted">Confirms all pending detections as identifying without individual inspection, redacts verifier flags, then approves only versions that pass checks. This does not find missed identifiers; redaction may remove clinical information. Permission and two-person rules still apply.</span></span>
            </label>}
            <Button variant="primary" className="w-full" onClick={() => void prepare()} loading={busy || preparing}><UploadCloud className="h-4 w-4" />{busy ? "Processing records…" : resumable.length ? `Process ${workItems.length} file${workItems.length === 1 ? "" : "s"}` : `Protect ${queued.length} file${queued.length === 1 ? "" : "s"}`}</Button>
            <p className="text-center text-[11.5px] text-subtle">Files are encrypted on arrival. Each protected file is checked before release.</p>
          </>}
        </div>
      )}
    </div>
  );
}
