import { useEffect, useMemo, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../lib/api";
import { approveBatch, type ApprovalProgress, type ApprovalTarget } from "../lib/bulk-approve";
import type { DocRow } from "../lib/types";
import { Alert, Button, Field, Modal, inputCls } from "./ui";

export function BulkApproval({ documents, onDone, onWorkingChange }: {
  documents: DocRow[];
  onDone: () => void;
  onWorkingChange: (working: boolean) => void;
}) {
  const [open, setOpen] = useState(false);
  const [phase, setPhase] = useState<"confirm" | "working" | "done">("confirm");
  const [targets, setTargets] = useState<ApprovalTarget[]>([]);
  const [progress, setProgress] = useState<ApprovalProgress | null>(null);
  const [note, setNote] = useState("");
  const [stopping, setStopping] = useState(false);
  const [showFailures, setShowFailures] = useState(false);
  const cancelled = useRef(false);
  const running = useRef(false);
  const mounted = useRef(true);
  const ready = useMemo(() => documents.filter((document) => document.state === "AWAITING_APPROVAL" && document.current_version > 0), [documents]);

  useEffect(() => {
    mounted.current = true;
    return () => { mounted.current = false; cancelled.current = true; onWorkingChange(false); };
  }, [onWorkingChange]);

  const prepare = () => {
    setTargets(ready.map((document) => ({ id: document.id, name: document.name, version: document.current_version })));
    setNote(""); setProgress(null); setStopping(false); setShowFailures(false); setPhase("confirm"); setOpen(true);
  };
  const close = () => { if (phase !== "working") setOpen(false); };
  const start = async () => {
    if (phase !== "confirm" || !targets.length || running.current) return;
    running.current = true;
    cancelled.current = false;
    setPhase("working");
    onWorkingChange(true);
    try {
      const result = await approveBatch(targets, async (target) => {
        const approved = await api.post<{ version: number }>(`/api/documents/${encodeURIComponent(target.id)}/approve-checked`, {
          note: note.trim(), expected_version: target.version,
        });
        if (approved.version !== target.version) throw new Error("The server returned an unexpected approved version. Check the record before continuing.");
      }, () => cancelled.current, (next) => { if (mounted.current) setProgress(next); });
      if (mounted.current) { setProgress(result); setPhase("done"); }
    } finally {
      running.current = false;
      onWorkingChange(false);
      if (mounted.current) onDone();
    }
  };

  return <>
    <Button size="sm" variant="success" disabled={!ready.length} onClick={prepare}>Approve and release all ({ready.length})</Button>
    <Modal open={open} onClose={close} title="Approve and release records" footer={phase === "confirm" ? <>
      <Button variant="ghost" onClick={close}>Cancel</Button>
      <Button variant="success" onClick={() => void start()}>Approve {targets.length} record{targets.length === 1 ? "" : "s"}</Button>
    </> : phase === "working" ? <Button disabled={stopping} onClick={() => { cancelled.current = true; setStopping(true); }}>{stopping ? "Stopping…" : "Stop after current record"}</Button> : <Button onClick={close}>Close</Button>}>
      {phase === "confirm" ? <div className="space-y-4 text-sm">
        <p>This will approve the current versions of <strong>{targets.length}</strong> records ready for approval across your workspace, including records outside the current view.</p>
        <p>Each record must still pass the existing permission, verification and two-person approval checks. Changed records will be skipped. Approval makes them available for export; it does not download them.</p>
        <p>Keep this tab open while the batch runs. You can stop it after the current record.</p>
        <Field label="Approval note (optional)"><input className={inputCls} value={note} onChange={(event) => setNote(event.target.value)} maxLength={500} /></Field>
      </div> : <div className="space-y-3 text-sm" aria-live="polite">
        <p className="font-medium text-fg">{phase === "working" ? "Approving records…" : progress?.stopped ? "Approval stopped" : "Approval complete"}</p>
        <progress className="h-2 w-full accent-brand-400" value={progress?.attempted ?? 0} max={targets.length} aria-label="Approval progress" />
        <p>{progress?.attempted ?? 0} of {targets.length} attempted · {progress?.approved ?? 0} approved · {progress?.failures.length ?? 0} failed</p>
        {phase === "working" && <p className="text-xs text-muted">Keep this tab open. Each approval is checked and recorded separately.</p>}
        {phase === "done" && progress?.stopped && <p>{targets.length - progress.attempted} records were not attempted. You can run the action again for records still ready.</p>}
        {progress?.stopReason && <Alert>Stopped: {progress.stopReason}</Alert>}
        {phase === "done" && !!progress?.failures.length && <div>
          <button type="button" className="text-brand-300 hover:underline" aria-expanded={showFailures} onClick={() => setShowFailures((shown) => !shown)}>{showFailures ? "Hide failed records" : "View failed records"}</button>
          {showFailures && <><ul className="mt-2 max-h-48 space-y-2 overflow-y-auto text-xs">{progress.failures.slice(0, 100).map((failure) => <li key={failure.id}><Link to={`/documents/${encodeURIComponent(failure.id)}`} className="font-medium text-brand-300 hover:underline">{failure.name}</Link>: {failure.message}</li>)}</ul>{progress.failures.length > 100 && <p className="mt-2 text-xs text-muted">Showing the first 100 failures. Records that were not approved remain in the ready-to-approve list.</p>}</>}
        </div>}
      </div>}
    </Modal>
  </>;
}
