import clsx from "clsx";
import { ArrowLeft, Check, ClipboardCheck, Eraser, MousePointerSquareDashed, Plus, ShieldAlert, X } from "../components/icons";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { Highlighter, Legend, type Mark } from "../components/Highlighter";
import { useStepUp } from "../components/StepUp";
import { PageView, type Box } from "../components/PageView";
import { BulkReview } from "../components/BulkReview";
import { Alert, Badge, Button, Card, Empty, EntityChip, Field, PageHeader, ScoreBar, Spinner, StateBadge, inputCls } from "../components/ui";
import { api, ApiError } from "../lib/api";
import { ADDABLE_TYPES, prettyType } from "../lib/entities";
import { KIND_LABEL, ago } from "../lib/format";
import type { DocDetail, Finding } from "../lib/types";

interface QueueItem { id: string; name: string; kind: string; state: string; reason: string; pending: number; policy: string; owner: string; reviewer: string; updated_at: string }

export function ReviewQueue() {
  const [items, setItems] = useState<QueueItem[] | null>(null);
  const [error, setError] = useState("");
  const [attempt, setAttempt] = useState(0);
  const [offset, setOffset] = useState(0);
  const [hasMore, setHasMore] = useState(false);
  const bulkRunning = useRef(false);
  const setBulkRunning = useCallback((working: boolean) => { bulkRunning.current = working; }, []);
  const reloadQueue = useCallback(() => { setOffset(0); setAttempt((n) => n + 1); }, []);
  useEffect(() => { setItems(null); setHasMore(false); }, [offset]);
  useEffect(() => {
    let active = true;
    let inFlight = false;
    setError("");
    const load = async () => {
      if (inFlight) return;
      inFlight = true;
      try {
        const r = await api.get<{ items: QueueItem[]; has_more: boolean }>(`/api/reviews/page?limit=50&offset=${offset}`);
        if (active) { setItems(r.items); setHasMore(r.has_more); setError(""); }
      } catch (e) {
        if (active) {
          if (e instanceof ApiError && (e.status === 401 || e.status === 403)) { setItems(null); setHasMore(false); }
          setError(e instanceof Error ? e.message : "Could not load the review queue");
        }
      } finally { inFlight = false; }
    };
    const onVisible = () => { if (!document.hidden && !bulkRunning.current) void load(); };
    void load();
    const timer = window.setInterval(onVisible, 15000);
    document.addEventListener("visibilitychange", onVisible);
    return () => { active = false; window.clearInterval(timer); document.removeEventListener("visibilitychange", onVisible); };
  }, [attempt, offset]);
  return (
    <>
      <PageHeader eyebrow="Human in the loop" title="Review queue"
        description="Documents assigned to you that need a human decision: uncertain detections before protection, or verifier flags after it." />
      <BulkReview available={items !== null && !error} onDone={reloadQueue} onWorkingChange={setBulkRunning} />
      <Card padded={false}>
        {error && <Alert>{error}{items ? " Showing the last loaded queue." : ""} <Button onClick={() => setAttempt((n) => n + 1)}>Try again</Button></Alert>}
        {!items ? !error && <Spinner /> : items.length === 0 ? (
          <Empty icon={<ClipboardCheck className="h-5 w-5" />} title={offset ? "No more records" : "All clear"}>{offset ? "The queue may have changed. Return to the previous page." : "Nothing is waiting for your review."}</Empty>
        ) : (
          <ul className="divide-y divide-line">
            {items.map((i) => (
              <li key={i.id}>
                <Link to={`/review/${i.id}`} className="flex flex-wrap items-center gap-4 px-5 py-4 hover:bg-white/[0.02]">
                  <div className="min-w-0 flex-1">
                    <div className="truncate font-medium text-fg">{i.name}</div>
                    <div className="text-xs text-muted">{KIND_LABEL[i.kind]} · {i.policy} policy · uploaded by {i.owner}</div>
                  </div>
                  <div className="text-xs text-muted">{i.reason}</div>
                  <StateBadge state={i.state} />
                  {i.pending > 0 && <Badge tone="amber">{i.pending} pending</Badge>}
                  <span className="w-20 text-right text-xs text-subtle">{ago(i.updated_at)}</span>
                </Link>
              </li>
            ))}
          </ul>
        )}
        {items && (offset > 0 || hasMore) && <div className="flex items-center justify-between gap-3 border-t border-line px-5 py-3"><Button size="sm" disabled={offset === 0} onClick={() => setOffset((n) => Math.max(0, n - 50))}>Previous</Button><span className="text-xs text-muted">Page {Math.floor(offset / 50) + 1}</span><Button size="sm" disabled={!hasMore} onClick={() => setOffset((n) => n + 50)}>Next</Button></div>}
      </Card>
    </>
  );
}

interface Segment { id: string; label: string | null; text: string }
type Decision = "confirm" | "reject";
interface Addition { key: string; entity_type: string; segment: string; start: number; end: number; bbox?: number[][]; text?: string }

export function ReviewWorkspace() {
  const stepUp = useStepUp();
  const { id } = useParams();
  const nav = useNavigate();
  const [doc, setDoc] = useState<DocDetail | null>(null);
  const [findings, setFindings] = useState<Finding[]>([]);
  const [pages, setPages] = useState<number[][] | null>(null);
  const [segments, setSegments] = useState<Segment[]>([]);
  const [decisions, setDecisions] = useState<Record<string, Decision>>({});
  const [additions, setAdditions] = useState<Addition[]>([]);
  const [active, setActive] = useState<string | null>(null);
  const [addType, setAddType] = useState("PATIENT_NAME");
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const [onlyRelevant, setOnlyRelevant] = useState(true);
  const [unlocked, setUnlocked] = useState(false);

  const load = useCallback(async () => {
    setUnlocked(false);
    try {
      const d = await api.get<DocDetail>(`/api/documents/${id}`);
      setDoc(d);
      await stepUp.run(async () => {
        try {
          const [f, source] = await Promise.all([
            api.get<{ findings: Finding[]; pages: number[][] | null }>(`/api/documents/${id}/findings`),
            !["pdf", "image"].includes(d.kind)
              ? api.get<{ segments: Segment[] }>(`/api/documents/${id}/source`)
              : Promise.resolve(null),
          ]);
          setFindings(f.findings);
          setPages(f.pages);
          if (source) setSegments(source.segments);
          setUnlocked(true);
          setErr("");
        } catch (e) { setErr(e instanceof Error ? e.message : "Could not load review"); }
      }, d.needs_stepup);
    } catch (e) { setErr(e instanceof Error ? e.message : "Failed to load"); }
  }, [id, stepUp.run]);
  useEffect(() => {
    void load();
  }, [load]);

  const pending = findings.filter((f) => f.review === "pending");
  const decided = pending.filter((f) => decisions[f.id]).length;
  const paged = doc && ["pdf", "image"].includes(doc.kind);

  const stateOf = (f: Finding): Mark["state"] =>
    decisions[f.id] === "reject" || f.review === "rejected" ? "rejected"
      : f.review === "pending" && !decisions[f.id] ? "pending" : f.route === "suggest" ? "suggest" : "auto";

  const submit = async () => {
    setBusy(true);
    setErr("");
    try {
      await api.post(`/api/reviews/${id}/decisions`, {
        decisions: Object.entries(decisions).map(([finding_id, decision]) => ({ finding_id, decision })),
        additions: additions.map(({ entity_type, segment, start, end, bbox }) => ({ entity_type, segment, start, end, bbox })),
        note,
        complete: true,
      });
      nav(`/documents/${id}`);
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Submit failed");
    } finally {
      setBusy(false);
    }
  };

  if (err && !doc) return <Alert>{err} <Button onClick={load}>Try again</Button> <Link to="/review">Back to queue</Link></Alert>;
  if (!doc) return <Spinner />;

  return (
    <>
      <Link to={`/documents/${doc.id}`} className="mb-4 inline-flex items-center gap-1.5 text-xs font-medium text-muted hover:text-fg">
        <ArrowLeft className="h-3.5 w-3.5" /> Back to document
      </Link>
      <PageHeader eyebrow="Review workspace" title={doc.name}
        description="Confirm or reject each uncertain detection. Select text or draw a box to add anything the engine missed. Every decision is attributed and audited."
        actions={<StateBadge state={doc.state} />} />

      {stepUp.modal}
      {err && <div className="mb-4"><Alert>{err} <Button onClick={load}>Try again</Button></Alert></div>}
      {!unlocked && <div className="mb-4"><Button onClick={load}>Unlock review</Button></div>}
      {doc.state === "HITL_PENDING" && <ResolvePanel doc={doc} onDone={() => nav(`/documents/${doc.id}`)} />}

      {doc.state === "REVIEW_PENDING" && unlocked && (
        <div className="grid gap-6 xl:grid-cols-[minmax(0,1fr)_380px]">
          <Card padded={false}
            title={paged ? "Original pages" : "Original record"}
            subtitle={paged ? "Click a dashed box to decide. Drag on the page to add a region." : "Click a highlight to focus it. Select text to add a finding."}
            action={!paged && segments.length > 1 ? (
              <label className="flex items-center gap-2 text-xs text-muted">
                <input type="checkbox" checked={onlyRelevant} onChange={(e) => setOnlyRelevant(e.target.checked)} /> Only fields with findings
              </label>) : undefined}>
            <div className="max-h-[70vh] overflow-auto p-5">
              {paged ? (
                <div className="space-y-6">
                  {(pages ?? [[612, 792]]).map((size, i) => {
                    const pageNo = i + 1;
                    const boxes: Box[] = [
                      ...findings.filter((f) => f.bbox.some((b) => b[0] === pageNo)).flatMap((f) => f.bbox.filter((b) => b[0] === pageNo).map((b, k) => ({
                        id: `${f.id}#${k}`, page: pageNo, rect: [b[1], b[2], b[3], b[4]] as [number, number, number, number], type: f.entity_type,
                        category: f.category, state: stateOf(f),
                      }))),
                      ...additions.filter((a) => a.bbox?.[0]?.[0] === pageNo).map((a) => ({
                        id: a.key, page: pageNo, rect: a.bbox![0].slice(1) as [number, number, number, number], type: a.entity_type, category: "manual",
                      })),
                    ];
                    return (
                      <div key={pageNo}>
                        <div className="mb-2 text-xs font-medium text-muted">Page {pageNo}</div>
                        <PageView src={`/api/documents/${doc.id}/versions/0/pages/${pageNo}.png`} width={size[0]} height={size[1]} boxes={boxes}
                          onError={() => setErr("A document page could not be loaded. Check access and try again.")}
                          activeId={active ? `${active}#0` : null}
                          onBoxClick={(b) => {
                            const fid = b.id.split("#")[0];
                            const f = findings.find((x) => x.id === fid);
                            setActive(fid);
                            if (f?.review === "pending") setDecisions((d) => ({ ...d, [fid]: d[fid] === "confirm" ? "reject" : "confirm" }));
                          }}
                          onDraw={(rect) => setAdditions((a) => [...a, { key: `add-${Date.now()}`, entity_type: addType === "PATIENT_NAME" ? "HANDWRITTEN_FIELD" : addType, segment: `p${pageNo}`, start: -1, end: -1, bbox: [[pageNo, ...rect]] }])}
                        />
                      </div>
                    );
                  })}
                </div>
              ) : (
                <SegmentList segments={segments} findings={findings} additions={additions} active={active} stateOf={stateOf}
                  onlyRelevant={onlyRelevant} onFocus={setActive}
                  onSelect={(segment, start, end, text) => setAdditions((a) => [...a, { key: `add-${Date.now()}`, entity_type: addType, segment, start, end, text }])} />
              )}
            </div>
            <div className="flex flex-wrap items-center justify-between gap-3 border-t border-line px-5 py-3">
              <Legend categories={[...findings.map((f) => f.category), ...(additions.length ? ["manual"] : [])]} />
              <div className="flex items-center gap-2 text-xs text-muted">
                <MousePointerSquareDashed className="h-4 w-4" /> New items as
                <select className="rounded-md border-0 bg-white/[0.05] px-2 py-1 text-xs font-medium text-fg2" value={addType} onChange={(e) => setAddType(e.target.value)}>
                  {ADDABLE_TYPES.map((t) => <option key={t} value={t}>{prettyType(t)}</option>)}
                </select>
              </div>
            </div>
          </Card>

          <div className="space-y-4">
            <Card title={`Decisions · ${decided} of ${pending.length}`} subtitle="Pending items stay protected until decided"
              action={pending.length > 0 && (
                <div className="flex gap-1">
                  <Button size="sm" onClick={() => setDecisions(Object.fromEntries(pending.map((f) => [f.id, "confirm"])))}>Confirm all</Button>
                </div>)} padded={false}>
              <ul className="max-h-[46vh] divide-y divide-line overflow-auto">
                {pending.map((f) => (
                  <li key={f.id} onClick={() => setActive(f.id)}
                    className={clsx("cursor-pointer px-4 py-3", active === f.id && "bg-brand-500/100/[0.08]")}>
                    <div className="flex items-center justify-between gap-2">
                      <EntityChip type={f.entity_type} category={f.category} />
                      {f.sources.includes("ocr:coverage-review") ? <span className="text-xs text-muted">Not scored</span> : <ScoreBar value={f.score} />}
                    </div>
                    <div className="mt-1.5 font-mono text-[12.5px] text-fg">
                      {f.text ? <>{f.context && <span className="text-subtle">…{f.context[0].slice(-24)}</span>}<span className="rounded bg-amber-400/20 px-0.5 text-amber-100">{f.text}</span>{f.context && <span className="text-subtle">{f.context[1].slice(0, 24)}…</span>}</> : <span className="text-muted">Region on page {f.bbox[0]?.[0]}</span>}
                    </div>
                    <div className="mt-1 text-xs text-muted">{f.reasons[0]}</div>
                    <div className="mt-2 flex gap-2">
                      <Button size="sm" variant={decisions[f.id] === "confirm" ? "success" : "secondary"} onClick={(e) => { e.stopPropagation(); setDecisions((d) => ({ ...d, [f.id]: "confirm" })); }}>
                        <Check className="h-3.5 w-3.5" /> Identifying
                      </Button>
                      <Button size="sm" variant={decisions[f.id] === "reject" ? "danger" : "secondary"} onClick={(e) => { e.stopPropagation(); setDecisions((d) => ({ ...d, [f.id]: "reject" })); }}>
                        <X className="h-3.5 w-3.5" /> Not identifying
                      </Button>
                    </div>
                  </li>
                ))}
                {pending.length === 0 && <li className="px-4 py-6 text-center text-sm text-muted">No uncertain detections.</li>}
              </ul>
            </Card>

            <Card title={`Added by you · ${additions.length}`} padded={false}>
              <ul className="divide-y divide-line">
                {additions.map((a) => (
                  <li key={a.key} className="flex items-center justify-between gap-2 px-4 py-2.5">
                    <div className="min-w-0">
                      <EntityChip type={a.entity_type} category="manual" />
                      <div className="truncate font-mono text-xs text-fg2">{a.text ?? `page ${a.bbox?.[0][0]} region`}</div>
                    </div>
                    <button className="rounded p-1 text-subtle hover:bg-white/[0.06] hover:text-rose-300" onClick={() => setAdditions((x) => x.filter((y) => y.key !== a.key))}><Eraser className="h-4 w-4" /></button>
                  </li>
                ))}
                {additions.length === 0 && <li className="flex items-center gap-2 px-4 py-4 text-xs text-muted"><Plus className="h-4 w-4" />{paged ? "Drag on a page to protect a region." : "Select text in the record to protect it."}</li>}
              </ul>
            </Card>

            <Card>
              <Field label="Note for the audit trail (optional)"><input className={inputCls} value={note} onChange={(e) => setNote(e.target.value)} maxLength={300} /></Field>
              {err && <div className="mt-3"><Alert>{err}</Alert></div>}
              <Button variant="primary" className="mt-3 w-full" loading={busy} disabled={decided < pending.length} onClick={submit}>
                Submit and re-run protection
              </Button>
              {decided < pending.length && <p className="mt-2 text-center text-xs text-muted">Decide every pending item to continue.</p>}
            </Card>
          </div>
        </div>
      )}

      {!["REVIEW_PENDING", "HITL_PENDING"].includes(doc.state) && (
        <Alert tone="blue">This document is not waiting for review ({doc.state_reason || doc.state}).</Alert>
      )}
    </>
  );
}

function SegmentList({ segments, findings, additions, active, stateOf, onSelect, onFocus, onlyRelevant }: {
  segments: Segment[]; findings: Finding[]; additions: Addition[]; active: string | null; stateOf: (f: Finding) => Mark["state"];
  onSelect: (segment: string, start: number, end: number, text: string) => void; onFocus: (id: string) => void; onlyRelevant: boolean;
}) {
  const bySeg = useMemo(() => {
    const m: Record<string, Mark[]> = {};
    findings.forEach((f) => (m[f.segment] ??= []).push({ start: f.start, end: f.end, type: f.entity_type, category: f.category, id: f.id, state: stateOf(f) }));
    additions.filter((a) => a.start >= 0).forEach((a) => (m[a.segment] ??= []).push({ start: a.start, end: a.end, type: a.entity_type, category: "manual", id: a.key }));
    return m;
  }, [findings, additions, stateOf]);
  const shown = segments.length > 1 && onlyRelevant ? segments.filter((s) => bySeg[s.id]) : segments;
  return (
    <div className="space-y-3">
      {shown.slice(0, 400).map((s) => (
        <SegmentBlock key={s.id} seg={s} marks={bySeg[s.id] ?? []} active={active} onSelect={onSelect} onFocus={onFocus} labelled={segments.length > 1} />
      ))}
    </div>
  );
}

function SegmentBlock({ seg, marks, active, onSelect, onFocus, labelled }: {
  seg: Segment; marks: Mark[]; active: string | null; labelled: boolean;
  onSelect: (segment: string, start: number, end: number, text: string) => void; onFocus: (id: string) => void;
}) {
  const ref = useRef<HTMLDivElement>(null);
  const onMouseUp = () => {
    const sel = window.getSelection();
    if (!sel || sel.isCollapsed || !ref.current || !ref.current.contains(sel.anchorNode)) return;
    const range = sel.getRangeAt(0);
    const pre = document.createRange();
    pre.selectNodeContents(ref.current);
    pre.setEnd(range.startContainer, range.startOffset);
    const start = pre.toString().length;
    const text = range.toString();
    if (text.trim().length < 2) return;
    onSelect(seg.id, start, start + text.length, text);
    sel.removeAllRanges();
  };
  return (
    <div className={clsx(labelled && "rounded-lg border border-line px-3 py-2")}>
      {labelled && <div className="mb-1 font-mono text-[11px] text-subtle">{seg.label ?? seg.id}</div>}
      <div ref={ref} onMouseUp={onMouseUp}>
        <Highlighter text={seg.text} marks={marks} activeId={active} onMarkClick={(m) => m.id && onFocus(m.id)} />
      </div>
    </div>
  );
}

function ResolvePanel({ doc, onDone }: { doc: DocDetail; onDone: () => void }) {
  const v = doc.verification;
  const [justification, setJustification] = useState("");
  const [busy, setBusy] = useState<string | null>(null);
  const [err, setErr] = useState("");
  const act = async (action: "redact" | "dismiss") => {
    setBusy(action);
    setErr("");
    try {
      await api.post(`/api/reviews/${doc.id}/resolve`, { action, justification });
      onDone();
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Failed");
    } finally {
      setBusy(null);
    }
  };
  return (
    <Card title={<span className="flex items-center gap-2"><ShieldAlert className="h-4 w-4 text-amber-500" /> The verifier flagged this version</span>}
      subtitle="A reviewer can redact every flagged region (a new version is created and fully re-verified) or dismiss review-level flags with a justification. Leaks and incomplete checks can never be dismissed.">
      <ul className="mb-4 space-y-2">
        {(v?.issues ?? []).map((i, k) => (
          <li key={k} className="flex items-center justify-between rounded-lg border border-line px-3 py-2 text-sm">
            <div className="flex items-center gap-3"><EntityChip type={i.entity_type} /><span className="text-xs text-muted">{i.check} · {i.detail}</span></div>
            <Badge tone={i.severity === "leak" ? "rose" : "amber"}>{i.severity}</Badge>
          </li>
        ))}
      </ul>
      <div className="grid gap-4 md:grid-cols-2">
        <div className="rounded-lg border border-line p-4">
          <div className="text-sm font-medium text-fg">Redact all flagged regions</div>
          <p className="mt-1 text-xs text-muted">Creates version {doc.current_version + 1} and re-runs every required check.</p>
          <Button className="mt-3" variant="primary" loading={busy === "redact"} onClick={() => act("redact")}>Redact and re-verify</Button>
        </div>
        <div className="rounded-lg border border-line p-4">
          <div className="text-sm font-medium text-fg">Dismiss review-level flags</div>
          <input className={clsx(inputCls, "mt-2")} placeholder="Justification (min. 10 characters)" value={justification} onChange={(e) => setJustification(e.target.value)} />
          <Button className="mt-3" loading={busy === "dismiss"} disabled={justification.length < 10 || v?.outcome !== "HITL_REQUIRED"} onClick={() => act("dismiss")}>Dismiss with justification</Button>
        </div>
      </div>
      {err && <div className="mt-3"><Alert>{err}</Alert></div>}
    </Card>
  );
}
