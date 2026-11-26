import clsx from "clsx";
import { AlertCircle, Check, ChevronLeft, ChevronRight, ClipboardCheck, FileSearch, FileText, Loader2, LockKeyhole, ScanLine, ShieldCheck, UploadCloud, Minus, Plus, Maximize2, Minimize2, Download, Layers, Files, UserRound, CalendarDays, Phone, MapPin, IdCard, Scan, Clock3, X } from "../components/icons";
import { useCallback, useEffect, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { Highlighter, type Mark } from "../components/Highlighter";
import { PageView, type Box } from "../components/PageView";
import { useStepUp } from "../components/StepUp";
import { Uploader, useUploadQueue } from "../components/Upload";
import { Alert, Button, Card, OutcomeBadge, Spinner, StateBadge } from "../components/ui";
import { api } from "../lib/api";
import { ACTIVE_STATES, processingStages } from "../lib/analysis";
import { useAuth } from "../lib/auth";
import { STATE_META, prettyType } from "../lib/entities";
import { bytes, KIND_LABEL, ago } from "../lib/format";
import type { DocDetail, Finding } from "../lib/types";

const STAGE_ICONS = [UploadCloud, FileSearch, ScanLine, LockKeyhole, ShieldCheck];
type Preview = { kind: string; text?: string; pages?: number; version: number };
type Segment = { id: string; label: string | null; text: string };

export default function LiveAnalysis() {
  const { me, can } = useAuth();
  const { setItems } = useUploadQueue();
  const [params, setParams] = useSearchParams();
  const id = params.get("document");
  const currentId = useRef(id);
  currentId.current = id;
  const [d, setD] = useState<DocDetail | null>(null);
  const [error, setError] = useState("");
  const [refreshingError, setRefreshingError] = useState(false);
  const [preview, setPreview] = useState<Preview | null>(null);
  const [previewError, setPreviewError] = useState("");
  const [pageError, setPageError] = useState("");
  const [previewAttempt, setPreviewAttempt] = useState(0);
  const [findings, setFindings] = useState<Finding[] | null>(null);
  const [segments, setSegments] = useState<Segment[]>([]);
  const [sensitiveError, setSensitiveError] = useState("");
  const [unlocked, setUnlocked] = useState(false);
  const [view, setView] = useState<"protected" | "original">("protected");
  const [page, setPage] = useState(1);
  const [zoom, setZoom] = useState(100);
  const [active, setActive] = useState<string | null>(null);
  const [fullscreen, setFullscreen] = useState(false);
  const [viewerNotice, setViewerNotice] = useState("");
  const viewerRef = useRef<HTMLElement>(null);
  useEffect(() => {
    const update = () => setFullscreen(document.fullscreenElement === viewerRef.current);
    document.addEventListener("fullscreenchange", update);
    return () => document.removeEventListener("fullscreenchange", update);
  }, []);
  const stepUp = useStepUp();
  const selectionKey = `medshield-last-document:${me?.tenant}:${me?.id}`;

  useEffect(() => {
    if (id) { try { sessionStorage.setItem(selectionKey, id); } catch { /* no persistence */ } }
    else if (params.get("new") !== "1") {
      try { const last = sessionStorage.getItem(selectionKey); if (last) setParams({ document: last }, { replace: true }); } catch { /* no persistence */ }
    }
  }, [id, params, selectionKey, setParams]);

  const clearSelection = (next: "new" | "closed") => {
    try { sessionStorage.removeItem(selectionKey); } catch { /* Selection is kept in memory only. */ }
    if (next === "new") setItems((items) => items.filter((item) => item.status !== "done"));
    setParams({ [next]: "1" });
  };

  const load = useCallback(async () => {
    if (!id) return;
    try { const next = await api.get<DocDetail>(`/api/documents/${encodeURIComponent(id)}`); if (currentId.current === id) { setD(next); setError(""); setRefreshingError(false); } }
    catch { if (currentId.current === id) { setError("Could not load this document. Check your connection or access and try again."); setRefreshingError(true); } }
  }, [id]);

  useEffect(() => {
    setD(null); setError(""); setPreview(null); setPreviewError(""); setPageError(""); setFindings(null); setSegments([]); setUnlocked(false); setView("protected"); setPage(1); setActive(null); setZoom(100);
    if (!id) return;
    let alive = true;
    const fetchDoc = async () => {
      try { const next = await api.get<DocDetail>(`/api/documents/${encodeURIComponent(id)}`); if (alive) { setD(next); setError(""); setRefreshingError(false); } }
      catch { if (alive) { setError("Could not load this document. Check your connection or access and try again."); setRefreshingError(true); } }
    };
    void fetchDoc();
    return () => { alive = false; };
  }, [id]);

  useEffect(() => {
    if (!id || !d || refreshingError || !ACTIVE_STATES.includes(d.state)) return;
    let alive = true;
    let timer: number;
    const poll = async () => {
      try {
        const next = await api.get<DocDetail>(`/api/documents/${encodeURIComponent(id)}`);
        if (!alive) return;
        setD(next); setError(""); setRefreshingError(false);
        if (ACTIVE_STATES.includes(next.state)) timer = window.setTimeout(poll, 3000);
      } catch {
        if (!alive) return;
        setError("Could not refresh this document. Check your connection and try again."); setRefreshingError(true);
      }
    };
    timer = window.setTimeout(poll, 3000);
    return () => { alive = false; window.clearTimeout(timer); };
  }, [id, d?.state, refreshingError]);

  useEffect(() => {
    if (!d?.can.view_content || !d.current_version) { setPreview(null); return; }
    let alive = true;
    setPreview(null); setPreviewError("");
    api.get<Preview>(`/api/documents/${d.id}/preview`).then((value) => { if (alive) setPreview(value); }).catch(() => { if (alive) setPreviewError("The protected preview could not be loaded."); });
    return () => { alive = false; };
  }, [d?.id, d?.current_version, d?.can.view_content, previewAttempt]);

  const unlock = () => {
    if (!d) return;
    stepUp.run(async () => {
      if (currentId.current !== d.id) return;
      setSensitiveError("");
      try {
        const result = await api.get<{ findings: Finding[] }>(`/api/documents/${d.id}/findings`);
        if (currentId.current === d.id) { setFindings(result.findings); setUnlocked(true); }
      } catch { if (currentId.current === d.id) setSensitiveError("Findings could not be opened. Your access or confirmation may have expired."); }
    }, d.needs_stepup);
  };
  const openOriginal = () => {
    if (!d) return;
    stepUp.run(async () => {
      if (currentId.current !== d.id) return;
      setSensitiveError("");
      try {
        const [result, source] = await Promise.all([
          api.get<{ findings: Finding[] }>(`/api/documents/${d.id}/findings`),
          d.kind === "pdf" ? Promise.resolve(null) : api.get<{ segments: Segment[] }>(`/api/documents/${d.id}/source`),
        ]);
        if (currentId.current === d.id) { setFindings(result.findings); setSegments(source?.segments ?? []); setUnlocked(true); setView("original"); setPage(1); setPageError(""); }
      } catch { if (currentId.current === d.id) setSensitiveError("The original could not be opened. Your access or confirmation may have expired."); }
    }, d.needs_stepup);
  };

  if (!id) return <>
    <div className="grid gap-6 lg:grid-cols-2"><Card title="Select a document" subtitle="Open a record to see its latest processing state."><p className="mb-4 text-sm text-muted">Your saved records and their results remain available in Documents.</p><div className="flex flex-wrap items-center gap-4"><Link className="empty-analysis-action inline-flex rounded-lg border border-line-strong px-4 py-2 text-sm font-medium text-fg" to="/documents">Browse documents</Link>{params.get("closed") === "1" && can("upload") && <Button onClick={() => clearSelection("new")}><UploadCloud size={16} /> New file</Button>}{can("playground") && <Link className="empty-analysis-action inline-flex rounded-lg px-3 py-2 text-sm font-medium text-brand-300" to="/playground/text">Try text analysis</Link>}</div></Card>
      {can("upload") && params.get("closed") !== "1" && <Card title="Upload a record"><Uploader compact /></Card>}</div>
  </>;
  if (d && d.id !== id) return <Spinner label="Loading document" />;
  if (!d) return error ? <Alert>{error} <Button onClick={load}>Try again</Button> <Button onClick={() => clearSelection("closed")}>Choose another document</Button> <Link to="/documents">Documents</Link></Alert> : <Spinner label="Loading document" />;

  const busy = ACTIVE_STATES.includes(d.state);
  const pageCount = Math.max(1, view === "protected" ? preview?.pages ?? 1 : d.summary.meta?.pages ?? 1);
  const paged = d.kind === "pdf" || d.kind === "image";
  const pageSizes = d.summary.meta?.page_sizes;
  const size = pageSizes?.[page - 1];
  const boxes: Box[] = view === "original" ? (findings ?? []).flatMap((f) => f.bbox.filter((b) => b[0] === page && b.length >= 5).map((b, i) => ({ id: `${f.id}#${i}`, page, rect: [b[1], b[2], b[3], b[4]] as [number, number, number, number], type: f.entity_type, category: f.category, state: f.review === "pending" ? "pending" : f.review === "rejected" ? "rejected" : f.route === "suggest" ? "suggest" : "auto" }))) : [];
  const currentSrc = `/api/documents/${d.id}/versions/${view === "original" ? 0 : preview?.version}/pages/${page}.png`;
  const stageList = processingStages(d);
  const analyzed = Object.keys(d.summary ?? {}).length > 0;
  const stageLabel = (state: string, detail: string) => detail.toLowerCase().includes("not reported") ? "Not reported" : ({ done: "Completed", active: "In progress", pending: "Pending", waiting: "Needs review", failed: "Attention" }[state] ?? state);
  const hasReview = d.can.review && ["REVIEW_PENDING", "HITL_PENDING"].includes(d.state);
  const selectFinding = (f: Finding) => {
    setActive(f.id);
    if (view === "original" && f.bbox[0]?.[0]) setPage(f.bbox[0][0]);
    if (view === "original" && !paged) document.getElementById(`segment-${f.segment}`)?.scrollIntoView({ block: "nearest", behavior: "smooth" });
  };
  const toggleFullscreen = async () => {
    try {
      if (document.fullscreenElement === viewerRef.current) await document.exitFullscreen();
      else await viewerRef.current?.requestFullscreen();
      setViewerNotice("");
    } catch { setViewerNotice("Fullscreen is unavailable in this browser."); }
  };
  return <>
    {error && <div className="mb-4"><Alert>{error} Showing the last available state. <Button onClick={load}>Retry</Button></Alert></div>}
    <section className="analysis-pipeline" aria-label="Document processing stages">
      {stageList.map((stage, i) => { const Icon = STAGE_ICONS[i]; return <div className={clsx("pipeline-step", `pipeline-${stage.state}`)} key={stage.name}>
        <div className="pipeline-icon">{stage.state === "done" ? <Check size={24} /> : stage.state === "failed" ? <AlertCircle size={22} /> : stage.state === "active" ? <Loader2 size={23} className="animate-spin" /> : <Icon size={22} />}</div>
        <div className="pipeline-copy"><div className="pipeline-name">{stage.name}</div><div className="pipeline-detail">{stage.detail}</div><span className="pipeline-status">{stageLabel(stage.state, stage.detail)}</span></div>
        {i < stageList.length - 1 && <span className="pipeline-line" aria-hidden="true" />}
      </div>; })}
    </section>
    <div className="analysis-grid">
      <div className="analysis-column">
        <section className="analysis-panel file-information" aria-label="File information">
          <div className="file-summary"><span className={clsx("file-type-icon", d.kind === "pdf" && "pdf")}>{d.kind === "pdf" ? "PDF" : <FileText size={21} />}</span><div className="min-w-0"><strong title={d.name}>{d.name}</strong><span>Uploaded {ago(d.created_at)}</span></div><span className="file-received"><Check size={17} /></span></div>
          <dl className="metadata-rows"><div><dt>File Type</dt><dd>{KIND_LABEL[d.kind] ?? d.kind}</dd></div><div><dt>Pages</dt><dd>{d.summary.meta?.pages ?? "Unavailable"}</dd></div><div><dt>File Size</dt><dd>{bytes(d.size)}</dd></div><div><dt>Status</dt><dd><StateBadge state={d.state} /></dd></div></dl>
          <div className="file-actions">{can("upload") && <button type="button" onClick={() => clearSelection("new")}><UploadCloud size={16} /> New file</button>}<button type="button" onClick={() => clearSelection("closed")}><X size={16} /> Discard from view</button></div>
          <p className="file-actions-hint">The saved record remains in Documents.</p>
        </section>
        <section className="analysis-panel progress-panel"><div className="panel-title-row"><h2>Processing Progress</h2>{busy && !refreshingError && <Loader2 size={17} className="animate-spin" />}</div>
          {busy && !refreshingError && <div className="analysis-progress" role="progressbar" aria-label="Processing; exact progress unavailable"><span /></div>}
          <div className="progress-message"><span>{STATE_META[d.state]?.label ?? d.state}</span><p>{refreshingError ? "Connection interrupted. Retry to check the existing job." : busy ? "Processing on the server. Exact progress is not reported." : d.state === "QUARANTINED" || d.state === "VERIFICATION_INCOMPLETE" ? d.state_reason || "Processing could not be completed. Open the record for recovery actions." : d.state_reason || "Current document state is available."}</p></div>
        </section>
        <section className="analysis-panel metrics-panel"><h2>Processing Metrics</h2><dl className="metric-rows"><div><dt><Layers size={19} /> Sensitive Entities</dt><dd>{d.summary.by_type ? Object.keys(d.summary.by_type).length : "—"}</dd></div><div><dt><FileSearch size={19} /> Total PII Instances</dt><dd>{analyzed ? d.findings : "—"}</dd></div><div><dt><ClipboardCheck size={19} /> Needs Review</dt><dd>{analyzed ? d.pending_review : "—"}</dd></div><div><dt><Files size={19} /> Pages</dt><dd>{d.summary.meta?.pages ?? "—"}</dd></div><div><dt><ShieldCheck size={19} /> Verification</dt><dd className="metric-status">{d.verification ? <OutcomeBadge outcome={d.verification.outcome} /> : "Not available"}</dd></div></dl></section>
      </div>
      <section ref={viewerRef} className="analysis-panel analysis-viewer" aria-label="Document viewer">
        <div className="viewer-heading"><div className="viewer-file"><span className="viewer-file-icon"><FileText size={20} /></span><div className="min-w-0"><strong title={d.name}>{d.name}</strong><small>{paged ? `Page ${page} of ${pageCount}` : "Text preview"}</small></div></div>
          <div className="viewer-tools"><div className="viewer-zoom"><button aria-label="Zoom out" disabled={zoom <= 70} onClick={() => setZoom((z) => Math.max(70, z - 10))}><Minus size={17} /></button><span>{zoom}%</span><button aria-label="Zoom in" disabled={zoom >= 160} onClick={() => setZoom((z) => Math.min(160, z + 10))}><Plus size={17} /></button></div>{document.fullscreenEnabled && <button className="viewer-tool" type="button" aria-label={fullscreen ? "Exit fullscreen" : "View fullscreen"} onClick={toggleFullscreen}>{fullscreen ? <Minimize2 size={18} /> : <Maximize2 size={18} />}</button>}{d.can.export && d.state === "APPROVED_FOR_EXPORT" && <Link className="viewer-tool" aria-label="Open download options" title="Open download options" to={`/documents/${d.id}`}><Download size={18} /></Link>}</div>
        </div>
        <div className="viewer-switch"><button type="button" className={clsx("viewer-tab", view === "protected" && "selected")} onClick={() => { setView("protected"); setPage(1); setPageError(""); }}>Protected</button>{d.can.view_content && (d.can.view_original || d.can.review) && <button type="button" className={clsx("viewer-tab", view === "original" && "selected")} onClick={openOriginal}>Original</button>}<span>{view === "original" ? "Sensitive original" : "Protected preview"}</span></div>
        {viewerNotice && <div className="viewer-notice"><Alert>{viewerNotice}</Alert></div>}
        {!d.can.view_content ? <div className="analysis-placeholder">Your role can view metadata only.</div> : view === "protected" && !d.current_version ? <div className="analysis-placeholder"><FileText size={28} /><p>The protected preview will appear when a version is available.</p></div> : view === "protected" && previewError ? <div className="viewer-notice"><Alert>{previewError} <Button onClick={() => setPreviewAttempt((n) => n + 1)}>Try again</Button></Alert></div> : pageError ? <div className="viewer-notice"><Alert>{pageError} <Button onClick={() => setPageError("")}>Try again</Button></Alert></div> : view === "protected" && !preview ? <Spinner label="Loading preview" /> : <>
          <div className="viewer-body">
            {paged && pageCount > 1 && <div className="viewer-thumbnails">{Array.from({ length: pageCount }, (_, i) => <button key={i} aria-label={`Go to page ${i + 1}`} aria-current={page === i + 1 ? "page" : undefined} onClick={() => setPage(i + 1)}><img loading="lazy" src={`/api/documents/${d.id}/versions/${view === "original" ? 0 : preview?.version}/pages/${i + 1}.png`} alt="" /><span>{i + 1}</span></button>)}</div>}
            <div className="viewer-scroll"><div className={clsx("viewer-paper", paged && "paged-paper")} style={{ width: `${zoom}%` }}>
              {paged ? view === "original" && size ? <PageView src={currentSrc} width={size[0]} height={size[1]} boxes={boxes} activeId={active ? `${active}#0` : null} onError={() => setPageError("The original page could not be rendered or access has expired.")} onBoxClick={(b) => setActive(b.id.split("#")[0])} /> : <img src={currentSrc} alt={`${view === "original" ? "Original" : "Protected"} page ${page}`} onError={() => setPageError("The document page could not be rendered or access has expired.")} />
                : view === "original" ? segments.map((segment) => { const marks: Mark[] = (findings ?? []).filter((f) => f.segment === segment.id).map((f) => ({ start: f.start, end: f.end, type: f.entity_type, category: f.category, id: f.id })); return <div key={segment.id} id={`segment-${segment.id}`} className="mb-4">{segment.label && <div className="mb-1 text-xs text-muted">{segment.label}</div>}<Highlighter text={segment.text} marks={marks} activeId={active} onMarkClick={(m) => setActive(m.id ?? null)} /></div>; }) : <pre>{preview?.text}</pre>}
            </div></div>
          </div>
          {paged && <div className="viewer-pagination"><button disabled={page <= 1} onClick={() => setPage((p) => p - 1)}><ChevronLeft size={17} /> Previous</button><label>Page <select aria-label="Document page" value={page} onChange={(e) => setPage(Number(e.target.value))}>{Array.from({ length: pageCount }, (_, i) => <option key={i} value={i + 1}>{i + 1}</option>)}</select> of {pageCount}</label><button className="next" disabled={page >= pageCount} onClick={() => setPage((p) => p + 1)}>Next <ChevronRight size={17} /></button></div>}
          {view === "original" && d.kind === "image" && segments.length > 0 && <details className="p-4 text-sm"><summary>Recognized text</summary><p className="my-2 text-xs text-muted">OCR may be incomplete or include alternative readings. Review the original image.</p>{segments.map((segment) => <pre key={segment.id} className="whitespace-pre-wrap break-words">{segment.text}</pre>)}</details>}
        </>}
      </section>
      <div className="analysis-column">
        <section className="analysis-panel entities-panel"><div className="entities-heading"><span><Scan size={24} /></span><div><h2>Detected Sensitive Entities</h2><p>{analyzed ? `${d.summary.by_type ? Object.keys(d.summary.by_type).length : "—"} entity types · ${d.findings} instances found` : "Waiting for detection results"}</p></div></div>
          {sensitiveError && <div className="entity-message"><Alert>{sensitiveError}</Alert></div>}
          {!analyzed ? <p className="entity-message">Findings will appear when analysis is available.</p> : !d.can.view_content ? <div className="entity-message"><div className="counts-list">{Object.entries(d.summary.by_type ?? {}).map(([type, count]) => <div key={type}><span>{prettyType(type)}</span><strong>{count}</strong></div>)}</div><p>Your role can view counts only.</p></div> : !unlocked ? <div className="entity-message"><p>{d.findings} detected instance{d.findings === 1 ? "" : "s"}. Open findings to view sensitive values.</p><Button onClick={unlock}>Open findings</Button></div> : findings?.length ? <><div className="entity-table-head"><span>ENTITY TYPE</span><span>VALUE (EXTRACTED)</span><span>DETECTION SCORE</span></div><div className="analysis-entities">{findings.map((f) => { const Icon = entityIcon(f.entity_type); return <button type="button" key={f.id} onClick={() => selectFinding(f)} className={clsx("analysis-entity", active === f.id && "selected")}><span className="entity-type"><Icon size={18} />{prettyType(f.entity_type)}</span><span className="entity-value">{f.text || (f.bbox[0]?.[0] ? `Region on page ${f.bbox[0][0]}` : "Region")}</span><span className="entity-confidence">{f.sources.includes("ocr:coverage-review") ? "Not scored" : `${(f.score * 100).toFixed(1)}%`}</span></button>; })}</div></> : <p className="entity-message">No sensitive entities were detected.</p>}
          {unlocked && view !== "original" && <p className="entity-hint">Open the original to locate findings, if your role permits it.</p>}
        </section>
        <section className="analysis-panel next-steps"><div className="recommendation"><span><ShieldCheck size={23} /></span><div><h2>{hasReview ? "Review Recommended" : "Document Protection"}</h2><p>{d.state === "REVIEW_PENDING" || d.state === "HITL_PENDING" ? "Findings need a reviewer before the workflow can continue." : d.verification ? "Verification results are available. Release follows your workspace approval rules." : "Protection and verification run as part of the document workflow."}</p></div></div>
          {hasReview && <Link className="analysis-action primary" to={`/review/${d.id}`}><ClipboardCheck size={17} /> Review findings</Link>}
          <div className="analysis-action-row"><Link className="analysis-action" to={`/documents/${d.id}`}><ShieldCheck size={17} /> Full record and verification</Link>{d.can.export && d.state === "APPROVED_FOR_EXPORT" && <Link className="analysis-action" to={`/documents/${d.id}`}><Download size={17} /> Download options</Link>}</div>
          {can("playground") && <Link className="text-analysis-link" to="/playground/text"><ScanLine size={15} /> Try text analysis</Link>}
        </section>
      </div>
    </div>
    {stepUp.modal}
  </>;
}

function entityIcon(type: string) {
  if (type.includes("NAME") || type === "PERSON") return UserRound;
  if (type.includes("DATE")) return CalendarDays;
  if (type === "PHONE") return Phone;
  if (type === "ADDRESS" || type === "PIN_CODE") return MapPin;
  if (type.includes("ID") || type.includes("AADHAAR") || type.includes("NUMBER")) return IdCard;
  if (type === "AGE") return Clock3;
  return FileSearch;
}
