import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../lib/api";
import { reviewBatch, reviewPollDelay, type ReviewProgress, type ReviewTarget } from "../lib/bulk-review";
import { useStepUp } from "./StepUp";
import { Alert, Button, Field, Modal, inputCls } from "./ui";

export function BulkReview({ available, onDone, onWorkingChange, compact = false }: { available: boolean; onDone: () => void; onWorkingChange: (working: boolean) => void; compact?: boolean }) {
  const stepUp = useStepUp();
  const [open, setOpen] = useState(false);
  const [preparing, setPreparing] = useState(false);
  const [error, setError] = useState("");
  const [phase, setPhase] = useState<"confirm" | "working" | "done">("confirm");
  const [findings, setFindings] = useState<Extract<ReviewTarget, { kind: "findings" }>[]>([]);
  const [flagged, setFlagged] = useState<Extract<ReviewTarget, { kind: "flags" }>[]>([]);
  const [retries, setRetries] = useState<Extract<ReviewTarget, { kind: "retry" }>[]>([]);
  const [mode, setMode] = useState<ReviewTarget["kind"]>("findings");
  const [excluded, setExcluded] = useState(0);
  const [progress, setProgress] = useState<ReviewProgress | null>(null);
  const [note, setNote] = useState("");
  const [stopping, setStopping] = useState(false);
  const [showIssues, setShowIssues] = useState(false);
  const cancelled = useRef(false);
  const running = useRef(false);
  const mounted = useRef(true);
  const targets: ReviewTarget[] = mode === "findings" ? findings : mode === "flags" ? flagged : retries;

  useEffect(() => {
    mounted.current = true;
    return () => { mounted.current = false; cancelled.current = true; onWorkingChange(false); };
  }, [onWorkingChange]);

  const loadManifest = async () => {
    if (!mounted.current) return;
    setPreparing(true); setError("");
    try {
      const manifest = await api.get<{
        items: Omit<Extract<ReviewTarget, { kind: "findings" }>, "kind">[];
        flagged: Omit<Extract<ReviewTarget, { kind: "flags" }>, "kind">[];
        retries: Omit<Extract<ReviewTarget, { kind: "retry" }>, "kind">[];
        excluded: number;
      }>("/api/reviews/confirm-all-manifest");
      if (!mounted.current) return;
      setFindings(manifest.items.map((target) => ({ ...target, kind: "findings" })));
      setFlagged(manifest.flagged.map((target) => ({ ...target, kind: "flags" })));
      setRetries(manifest.retries.map((target) => ({ ...target, kind: "retry" })));
      setMode(manifest.items.length ? "findings" : manifest.flagged.length ? "flags" : manifest.retries.length ? "retry" : "findings");
      setExcluded(manifest.excluded); setProgress(null); setNote("");
      setStopping(false); setShowIssues(false); setPhase("confirm"); setOpen(true);
    } catch (err) {
      if (mounted.current) setError(err instanceof Error ? err.message : "Could not prepare the review batch.");
    } finally { if (mounted.current) setPreparing(false); }
  };
  const prepare = async () => {
    setPreparing(true); setError("");
    try {
      const workspace = await api.get<{ stepup_required: boolean }>("/api/workspace");
      if (!mounted.current) return;
      setPreparing(false);
      await stepUp.run(loadManifest, workspace.stepup_required);
    } catch (err) {
      if (mounted.current) { setPreparing(false); setError(err instanceof Error ? err.message : "Could not prepare the review batch."); }
    }
  };
  const close = () => { if (phase !== "working") setOpen(false); };
  const start = async () => {
    if (phase !== "confirm" || !targets.length || running.current) return;
    running.current = true; cancelled.current = false; setPhase("working"); onWorkingChange(true);
    try {
      const result = await reviewBatch(targets, async (target) => {
        if (target.kind === "findings") {
          const response = await api.post<{ reprocessing: boolean }>(`/api/reviews/${encodeURIComponent(target.id)}/confirm-all-checked`, {
            expected_version: target.version, expected_finding_ids: target.finding_ids, note: note.trim(),
          });
          if (!response.reprocessing) throw new Error("The server did not start reprocessing. Check this record.");
        } else if (target.kind === "flags") {
          await api.post(`/api/reviews/${encodeURIComponent(target.id)}/redact-flags-checked`, {
            expected_version: target.version, expected_sha256: target.sha256,
          }, { timeoutMs: 240_000 });
        } else {
          const response = await api.post<{ reprocessing: boolean }>(`/api/reviews/${encodeURIComponent(target.id)}/retry-checked`, {
            expected_version: target.version, expected_state: target.state, expected_updated_at: target.updated_at,
          });
          if (!response.reprocessing) throw new Error("The server did not start reprocessing. Check this record.");
        }
      }, async (target, shouldStop) => {
        const deadline = Date.now() + 240_000;
        let pollAttempt = 0;
        while (!shouldStop()) {
          const document = await api.get<{ state: string }>(`/api/documents/${encodeURIComponent(target.id)}`);
          if (!["RECEIVED", "PROCESSING", "PROTECTING"].includes(document.state)) return document.state;
          if (Date.now() >= deadline) throw new Error("Reprocessing is taking longer than expected; check the record before continuing.");
          await new Promise((resolve) => window.setTimeout(resolve, reviewPollDelay(pollAttempt++)));
        }
        return null;
      }, () => cancelled.current, (next) => { if (mounted.current) setProgress(next); });
      if (mounted.current) { setProgress(result); setPhase("done"); }
    } finally {
      running.current = false; onWorkingChange(false);
      if (mounted.current) onDone();
    }
  };

  return <div className={compact ? "" : "mb-4"}>
    <div className="flex justify-end"><Button size={compact ? "sm" : "md"} variant="primary" disabled={!available} loading={preparing} onClick={() => void prepare()}>Review all</Button></div>
    {error && <div className="mt-3"><Alert>{error}</Alert></div>}
    {stepUp.modal}
    <Modal open={open} onClose={close} title="Review records in bulk" footer={phase === "confirm" ? <>
      <Button variant="ghost" onClick={close}>Cancel</Button>
      <Button variant="primary" disabled={!targets.length} onClick={() => void start()}>{mode === "findings" ? "Confirm all pending findings" : mode === "flags" ? "Redact all flagged regions" : "Retry processing"}</Button>
    </> : phase === "working" ? <Button disabled={stopping} onClick={() => { cancelled.current = true; setStopping(true); }}>{stopping ? "Stopping…" : "Stop after current record"}</Button> : <Button onClick={close}>Close</Button>}>
      {phase === "confirm" ? <div className="space-y-3 text-sm">
        <fieldset className="space-y-2"><legend className="mb-2 font-medium text-fg">Choose a bulk action</legend>
          <label className="flex cursor-pointer items-start gap-3 rounded-lg border border-line p-3"><input type="radio" name="bulk-review-action" checked={mode === "findings"} onChange={() => setMode("findings")} disabled={!findings.length} /><span><strong className="block text-fg">Confirm pending detections ({findings.length} records)</strong><span className="text-xs text-muted">Mark every pending detection as identifying, then re-run protection.</span></span></label>
          <label className="flex cursor-pointer items-start gap-3 rounded-lg border border-line p-3"><input type="radio" name="bulk-review-action" checked={mode === "flags"} onChange={() => setMode("flags")} disabled={!flagged.length} /><span><strong className="block text-fg">Redact verifier flags ({flagged.length} records)</strong><span className="text-xs text-muted">Redact all flagged regions and verify again; flags are never dismissed.</span></span></label>
          <label className="flex cursor-pointer items-start gap-3 rounded-lg border border-line p-3"><input type="radio" name="bulk-review-action" checked={mode === "retry"} onChange={() => setMode("retry")} disabled={!retries.length} /><span><strong className="block text-fg">Retry blocked processing ({retries.length} records)</strong><span className="text-xs text-muted">Try processing quarantined or incomplete records again.</span></span></label>
        </fieldset>
        {mode === "findings" ? <><p>This marks all <strong>{findings.reduce((total, target) => total + target.finding_ids.length, 0)} pending findings</strong> as identifying across {findings.length} records.</p><p>It does not check for identifiers the detector missed. Inspect records individually if a different decision or an added finding is needed.</p></> : mode === "flags" ? <p>This redacts every flagged region across {flagged.length} records. Redaction may remove useful clinical information; inspect records individually if you need a different decision.</p> : <p>This retries processing for {retries.length} blocked records. Unsupported or problematic files may remain blocked and need individual attention.</p>}
        {excluded > 0 && <Alert tone="amber">{excluded} record{excluded === 1 ? " needs" : "s need"} individual review because it has no eligible findings or flagged regions, no protected version, or more than 2,000 pending findings.</Alert>}
        <p>Changed records will be skipped. This does not approve or release documents. Keep this tab open while the batch runs.</p>
        {mode === "findings" && <Field label="Review note (optional)"><input className={inputCls} value={note} onChange={(event) => setNote(event.target.value)} maxLength={300} /></Field>}
      </div> : <div className="space-y-3 text-sm" aria-live="polite">
        <p className="font-medium text-fg">{phase === "working" ? "Reviewing and verifying records…" : progress?.stopped ? "Bulk review stopped" : "Bulk review complete"}</p>
        <progress className="h-2 w-full accent-brand-400" value={progress?.attempted ?? 0} max={targets.length} aria-label="Review progress" />
        <p>{progress?.attempted ?? 0} of {targets.length} finished · {progress?.submitted ?? 0} submitted · {progress?.issues.length ?? 0} need attention</p>
        {phase === "working" && <p className="text-xs text-muted">{progress?.current ? `Working on ${progress.current}. ` : ""}Records are verified one at a time. Keep this tab open.</p>}
        {phase === "done" && progress?.stopped && <p>{targets.length - progress.attempted} records were not attempted. A submitted record may still be processing.</p>}
        {progress?.stopReason && <Alert>Stopped: {progress.stopReason}</Alert>}
        {phase === "done" && !!progress?.issues.length && <div>
          <button type="button" className="text-brand-300 hover:underline" aria-expanded={showIssues} onClick={() => setShowIssues((shown) => !shown)}>{showIssues ? "Hide records needing attention" : "View records needing attention"}</button>
          {showIssues && <><ul className="mt-2 max-h-48 space-y-2 overflow-y-auto text-xs">{progress.issues.slice(0, 100).map((issue) => <li key={issue.id}><Link to={`/documents/${encodeURIComponent(issue.id)}`} className="font-medium text-brand-300 hover:underline">{issue.name}</Link>: {issue.message}</li>)}</ul>{progress.issues.length > 100 && <p className="mt-2 text-xs text-muted">Showing the first 100 records needing attention.</p>}</>}
        </div>}
      </div>}
    </Modal>
  </div>;
}
