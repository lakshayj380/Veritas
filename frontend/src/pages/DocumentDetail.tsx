import clsx from "clsx";
import {
  ArrowLeft, Check, CheckCircle2, CircleAlert, ClipboardCheck, Download, FileDown, Flame, GitBranch, KeyRound, XCircle,
} from "../components/icons";
import { useCallback, useEffect, useRef, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { useStepUp } from "../components/StepUp";
import {
  Alert, Badge, Button, Card, EntityChip, Field, Modal, Mono, OutcomeBadge, PageHeader, ScoreBar, Spinner, StateBadge, Tabs, inputCls,
} from "../components/ui";
import { api, download } from "../lib/api";
import { STATE_META, prettyType } from "../lib/entities";
import { KIND_LABEL, bytes, stamp, short } from "../lib/format";
import type { DocDetail, Finding } from "../lib/types";

const STEPS = ["Uploaded", "Scanned", "Reviewed", "Protected", "Verified", "Approved", "Downloaded"];
const AUD: Record<string, string> = { research: "for a research team", public: "for publication", internal: "for internal colleagues" };

export default function DocumentDetail() {
  const { id } = useParams();
  const nav = useNavigate();
  const [d, setD] = useState<DocDetail | null>(null);
  const [error, setError] = useState("");
  const [tab, setTab] = useState<"preview" | "original" | "findings" | "verification" | "versions" | "timeline" | "columns">("preview");
  const stepUp = useStepUp();
  const [approveOpen, setApproveOpen] = useState(false);
  const [exportOpen, setExportOpen] = useState(false);
  const [shredOpen, setShredOpen] = useState(false);
  const [retryBusy, setRetryBusy] = useState(false);
  const [retryError, setRetryError] = useState("");

  const requestSequence = useRef(0);
  const load = useCallback(() => {
    const sequence = ++requestSequence.current;
    return api.get<DocDetail>(`/api/documents/${id}`).then((doc) => {
      if (sequence === requestSequence.current) { setD(doc); setError(""); }
    }).catch((e) => { if (sequence === requestSequence.current) setError(e instanceof Error ? e.message : "Could not load record"); });
  }, [id]);
  useEffect(() => {
    setD(null); setTab("preview"); setError("");
    void load();
    return () => { requestSequence.current++; };
  }, [load]);
  useEffect(() => {
    if (!d || !["RECEIVED", "PROCESSING", "PROTECTING"].includes(d.state)) return;
    const t = setInterval(load, 2000);
    return () => clearInterval(t);
  }, [d, load]);

  if (error) return <Alert>{error} <Button onClick={load}>Try again</Button> <Link to="/documents">Back to records</Link></Alert>;
  if (!d || d.id !== id) return <Spinner />;

  const step = d.exports.length ? 7 : d.state === "APPROVED_FOR_EXPORT" ? 6 : STATE_META[d.state]?.step ?? 0;
  const blocked = ["QUARANTINED", "VERIFICATION_INCOMPLETE", "HITL_PENDING"].includes(d.state);

  return (
    <>
      <Link to="/documents" className="mb-4 inline-flex items-center gap-1.5 text-xs font-medium text-muted hover:text-fg">
        <ArrowLeft className="h-3.5 w-3.5" /> Documents
      </Link>
      <PageHeader
        eyebrow={`${KIND_LABEL[d.kind]} · ${bytes(d.size)} · ${AUD[d.policy] ?? d.policy}`}
        title={d.name}
        description={<>{d.purpose} · uploaded by {d.owner}</>}
        actions={<>
          <Link className="record-action inline-flex items-center gap-2 rounded-lg border px-3.5 py-2 text-[13px] font-medium" to={`/playground?document=${encodeURIComponent(d.id)}`}>View analysis</Link>
          {d.can.review && d.can.view_content && ["VERIFICATION_INCOMPLETE", "QUARANTINED"].includes(d.state) && (
            <Button loading={retryBusy} onClick={async () => {
              setRetryBusy(true); setRetryError("");
              try {
                await api.post(`/api/documents/${d.id}/reprocess`);
                setD({ ...d, state: "PROCESSING" });
                setTimeout(() => { void load(); }, 2000);
              } catch (e) { setRetryError(e instanceof Error ? e.message : "Could not retry processing"); }
              finally { setRetryBusy(false); }
            }}>Retry processing</Button>
          )}
          {d.can.review && ["REVIEW_PENDING", "HITL_PENDING"].includes(d.state) && (
            <Link to={`/review/${d.id}`}><Button variant="primary"><ClipboardCheck className="h-4 w-4" /> Review findings</Button></Link>
          )}
          {d.can.approve && d.state === "AWAITING_APPROVAL" && (
            <Button variant="success" onClick={() => setApproveOpen(true)}><Check className="h-4 w-4" /> Approve and release</Button>
          )}
          {d.can.export && d.state === "APPROVED_FOR_EXPORT" && (
            <Button variant="primary" onClick={() => setExportOpen(true)}><Download className="h-4 w-4" /> Download protected file</Button>
          )}
          {d.can.view_original && (
            <Button onClick={() => stepUp.run(() => download(`/api/documents/${d.id}/original`, "original").then(load).catch((e) => setError(e.message)), d.needs_stepup)}>
              <KeyRound className="h-4 w-4" /> Download original
            </Button>
          )}
          {d.can.shred && (
            <Button variant="ghost" className="text-rose-300 hover:bg-rose-400/10" onClick={() => stepUp.run(() => setShredOpen(true), d.needs_stepup)}>
              <Flame className="h-4 w-4" /> Delete
            </Button>
          )}
        </>}
      />
      {retryError && <div className="mb-6"><Alert>{retryError}</Alert></div>}
      {d.state === "AWAITING_APPROVAL" && !d.can.approve && (
        <div className="mb-6"><Alert tone="blue">This record has passed its checks and is waiting for an eligible privacy officer to approve release. Your workspace approval settings determine who can approve it.</Alert></div>
      )}

      <Card className="mb-6 overflow-x-auto">
        <div className="flex items-center justify-between gap-4">
          <div className="flex min-w-[570px] flex-1 items-center">
            {STEPS.map((s, i) => (
              <div key={s} className="flex flex-1 items-center last:flex-none">
                <div className="flex flex-col items-center gap-1.5">
                  <div className={clsx("record-step flex h-7 w-7 items-center justify-center rounded-full text-xs font-semibold",
                    i < step ? "record-step-done" : i === step ? (blocked ? "record-step-blocked" : "record-step-active") : "record-step-pending")}>
                    {i < step ? <Check className="h-3.5 w-3.5" /> : i + 1}
                  </div>
                  <span className={clsx("text-[11px] font-medium", i <= step ? "text-fg2" : "text-subtle")}>{s}</span>
                </div>
                {i < STEPS.length - 1 && <div className={clsx("record-step-line mx-2 mb-5 h-0.5 flex-1 rounded", i < step && "record-step-line-done")} />}
              </div>
            ))}
          </div>
        </div>
        <div className="mt-4 flex flex-wrap items-center gap-3 border-t border-line pt-4 text-sm">
          <StateBadge state={d.state} />
          <span className="text-fg2">{d.state_reason}</span>
          {d.verification && <span className="ml-auto"><OutcomeBadge outcome={d.verification.outcome} /></span>}
        </div>
      </Card>

      <Tabs value={tab} onChange={(next) => {
        if (next === "original" || next === "findings") stepUp.run(() => setTab(next), d.needs_stepup);
        else setTab(next);
      }} tabs={[
        { key: "preview", label: "Protected preview" },
        ...(d.can.view_content && d.can.view_original ? [{ key: "original" as const, label: "Original" }] : []),
        { key: "findings", label: "Findings", count: d.findings },
        { key: "verification", label: "Verification" },
        { key: "versions", label: "Versions", count: d.versions.length },
        { key: "timeline", label: "Audit timeline", count: d.timeline.length },
        ...(d.summary.profile ? [{ key: "columns" as const, label: "Column profile" }] : []),
      ]} />
      <div className="mt-5">
        {tab === "preview" && <Preview d={d} />}
        {tab === "original" && <Original d={d} onRetry={() => stepUp.run(() => { setTab("preview"); setTimeout(() => setTab("original"), 0); }, d.needs_stepup)} />}
        {tab === "findings" && <Findings d={d} />}
        {tab === "verification" && <VerificationView d={d} />}
        {tab === "versions" && <Versions d={d} />}
        {tab === "timeline" && <Timeline d={d} />}
        {tab === "columns" && <Columns d={d} />}
      </div>

      {stepUp.modal}
      <ApproveModal open={approveOpen} onClose={() => setApproveOpen(false)} d={d} onDone={load} />
      <ExportModal open={exportOpen} onClose={() => setExportOpen(false)} d={d} onDone={load} />
      <ShredModal open={shredOpen} onClose={() => setShredOpen(false)} d={d} onDone={() => nav("/documents")} />
    </>
  );
}

function Preview({ d }: { d: DocDetail }) {
  const [data, setData] = useState<{ kind: string; text?: string; pages?: number; version: number } | null>(null);
  const [err, setErr] = useState("");
  useEffect(() => {
    if (!d.can.view_content) return;
    if (!d.current_version) return;
    api.get<{ kind: string; text?: string; pages?: number; version: number }>(`/api/documents/${d.id}/preview`).then(setData).catch((e) => setErr(e.message));
  }, [d.id, d.current_version, d.can.view_content]);
  if (!d.can.view_content) return <Alert tone="blue">Your role sees document metadata only. Content is visible to the owner, the assigned reviewer and privacy officers.</Alert>;
  if (!d.current_version) return <Alert tone="amber">No protected version yet. Current stage: {STATE_META[d.state]?.label ?? d.state}.</Alert>;
  if (err) return <Alert>{err}</Alert>;
  if (!data) return <Spinner />;
  return (
    <Card padded={false} title={`Version ${data.version}`} subtitle="Protected candidate. Downloads happen only through an approved export.">
      {data.kind === "pages" ? (
        <div className="grid gap-4 p-5 lg:grid-cols-2">
          {Array.from({ length: data.pages ?? 1 }, (_, i) => (
            <img key={i} loading="lazy" src={`/api/documents/${d.id}/versions/${data.version}/pages/${i + 1}.png`} onError={() => setErr("A protected page could not be loaded. Check access and try again.")} alt={`Page ${i + 1}`} className="w-full rounded-lg border border-line" />
          ))}
        </div>
      ) : data.kind === "csv" ? (
        <CsvTable text={data.text ?? ""} />
      ) : (
        <pre className="max-h-[560px] overflow-auto whitespace-pre-wrap break-words px-5 py-4 font-mono text-[13px] leading-6 text-fg">{data.text}</pre>
      )}
    </Card>
  );
}

function Original({ d, onRetry }: { d: DocDetail; onRetry: () => void }) {
  const [segs, setSegs] = useState<{ id: string; label: string | null; text: string }[] | null>(null);
  const [err, setErr] = useState("");
  const paged = d.kind === "pdf" || d.kind === "image";
  useEffect(() => {
    if (paged) return;
    api.get<{ segments: { id: string; label: string | null; text: string }[] }>(`/api/documents/${d.id}/source`).then((r) => setSegs(r.segments)).catch((e) => setErr(e.message));
  }, [d.id, paged]);
  if (err) return <Alert>{err} <Button onClick={onRetry}>Try again</Button></Alert>;
  const pages = (d.summary.meta?.pages as number | undefined) ?? 1;
  return (
    <Card padded={false} title="Original, as uploaded" subtitle="Unprotected. Visible to privacy officers and the assigned reviewer; every view is recorded in the audit trail.">
      {paged ? (
        <div className="grid gap-4 p-5 lg:grid-cols-2">
          {Array.from({ length: pages }, (_, i) => (
            <img key={i} loading="lazy" src={`/api/documents/${d.id}/versions/0/pages/${i + 1}.png`} onError={() => setErr("Could not open this page. Your password confirmation may have expired.")} alt={`Original page ${i + 1}`} className="w-full rounded-lg border border-line" />
          ))}
        </div>
      ) : !segs ? <Spinner /> : d.kind === "text" ? (
        <pre className="max-h-[560px] overflow-auto whitespace-pre-wrap break-words px-5 py-4 font-mono text-[13px] leading-6 text-fg">{segs.map((s) => s.text).join("\n")}</pre>
      ) : (
        <div className="max-h-[560px] divide-y divide-line overflow-auto">
          {segs.map((s) => (
            <div key={s.id} className="flex flex-col gap-1 px-5 py-2 text-[13px] sm:flex-row sm:gap-4">
              <span className="w-full shrink-0 truncate font-mono sm:w-48 text-[11.5px] text-subtle">{s.label ?? s.id}</span>
              <span className="min-w-0 break-words font-mono text-fg">{s.text}</span>
            </div>
          ))}
        </div>
      )}
    </Card>
  );
}

function CsvTable({ text }: { text: string }) {
  const rows = text.trim().split(/\r?\n/).map(parseCsvLine);
  return (
    <div className="max-h-[560px] overflow-auto">
      <table className="w-full text-sm">
        <thead className="sticky top-0 bg-white/[0.02] text-left font-mono text-[10.5px] font-medium uppercase tracking-[0.12em] text-subtle">
          <tr>{rows[0]?.map((h, i) => <th key={i} className="whitespace-nowrap px-4 py-2">{h}</th>)}</tr>
        </thead>
        <tbody className="divide-y divide-line">
          {rows.slice(1).map((r, i) => <tr key={i}>{r.map((c, j) => <td key={j} className="whitespace-nowrap px-4 py-2 font-mono text-[12.5px] text-fg2">{c}</td>)}</tr>)}
        </tbody>
      </table>
    </div>
  );
}

function parseCsvLine(line: string): string[] {
  const out: string[] = [];
  let cur = "";
  let q = false;
  for (let i = 0; i < line.length; i++) {
    const c = line[i];
    if (q) {
      if (c === '"' && line[i + 1] === '"') { cur += '"'; i++; } else if (c === '"') q = false; else cur += c;
    } else if (c === '"') q = true;
    else if (c === ",") { out.push(cur); cur = ""; } else cur += c;
  }
  out.push(cur);
  return out;
}

function Findings({ d }: { d: DocDetail }) {
  const [fs, setFs] = useState<Finding[] | null>(null);
  const [err, setErr] = useState("");
  useEffect(() => {
    if (!d.can.view_content) return;
    api.get<{ findings: Finding[] }>(`/api/documents/${d.id}/findings`).then((r) => setFs(r.findings)).catch((e) => setErr(e.message));
  }, [d.id, d.can.view_content]);
  if (!d.can.view_content) {
    return (
      <Card title="Findings by type" subtitle="Counts only: values are never stored outside encrypted objects">
        <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
          {Object.entries(d.summary.by_type ?? {}).map(([t, n]) => (
            <div key={t} className="flex items-center justify-between rounded-lg bg-white/[0.02] px-3 py-2"><EntityChip type={t} /><span className="tabular-nums text-fg2">{n}</span></div>
          ))}
        </div>
      </Card>
    );
  }
  if (err) return <Alert>{err}</Alert>;
  if (!fs) return <Spinner />;
  return (
    <Card padded={false}>
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead className="bg-white/[0.02] text-left font-mono text-[10.5px] font-medium uppercase tracking-[0.12em] text-subtle">
            <tr><th className="px-5 py-2.5">Type</th><th className="px-3 py-2.5">Value</th><th className="px-3 py-2.5">Where</th><th className="px-3 py-2.5">Score</th><th className="px-3 py-2.5">Decision</th><th className="px-3 py-2.5">Evidence</th></tr>
          </thead>
          <tbody className="divide-y divide-line">
            {fs.map((f) => (
              <tr key={f.id} className="align-top">
                <td className="px-5 py-2.5"><EntityChip type={f.entity_type} /></td>
                <td className="max-w-[240px] px-3 py-2.5 font-mono text-[12.5px] text-fg">{f.text || <span className="text-subtle">region</span>}</td>
                <td className="px-3 py-2.5 text-xs text-muted">{f.label ?? f.segment}{f.bbox.length ? ` · page ${f.bbox[0][0]}` : ""}</td>
                <td className="px-3 py-2.5">{f.sources.includes("ocr:coverage-review") ? <span className="text-xs text-muted">Not scored</span> : <ScoreBar value={f.score} />}</td>
                <td className="px-3 py-2.5">
                  <Badge tone={f.review === "pending" ? "amber" : f.review === "rejected" ? "slate" : f.review === "confirmed" ? "emerald" : "blue"}>
                    {f.review === "not_required" ? f.route : f.review}
                  </Badge>
                </td>
                <td className="px-3 py-2.5 text-xs text-muted">{f.reasons[0]}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Card>
  );
}

function VerificationView({ d }: { d: DocDetail }) {
  const v = d.verification;
  if (!v) return <Alert tone="amber">Not verified yet.</Alert>;
  return (
    <div className="grid gap-6 lg:grid-cols-[1.2fr_1fr]">
      <Card title="Checks on the saved output" subtitle={`Required coverage ${(v.coverage * 100).toFixed(0)}% · a check that cannot run is never a pass`}>
        <ul className="divide-y divide-line">
          {v.checks.map((c) => (
            <li key={c.name} className="flex items-start gap-3 py-2.5">
              {c.status === "passed" ? <CheckCircle2 className="mt-0.5 h-4 w-4 text-emerald-500" /> : c.status === "failed" ? <XCircle className="mt-0.5 h-4 w-4 text-rose-500" /> : <CircleAlert className="mt-0.5 h-4 w-4 text-amber-500" />}
              <div className="flex-1">
                <div className="text-sm font-medium text-fg">{c.name.replace(/_/g, " ")}</div>
                <div className="text-xs text-muted">{c.detail}</div>
              </div>
              <Badge tone={c.status === "passed" ? "emerald" : c.status === "failed" ? "rose" : "amber"}>{c.status}</Badge>
            </li>
          ))}
        </ul>
      </Card>
      <Card title="Issues" subtitle="Types and locations only: reports never contain the values">
        {v.issues.length === 0 ? <div className="text-sm text-muted">No issues in the current version.</div> : (
          <ul className="space-y-2">
            {v.issues.map((i, k) => (
              <li key={k} className="rounded-lg border border-line px-3 py-2 text-sm">
                <div className="flex items-center justify-between"><EntityChip type={i.entity_type} /><Badge tone={i.severity === "leak" ? "rose" : "amber"}>{i.severity}</Badge></div>
                <div className="mt-1 text-xs text-muted">{i.check} · {i.detail}</div>
              </li>
            ))}
          </ul>
        )}
      </Card>
    </div>
  );
}

function Versions({ d }: { d: DocDetail }) {
  return (
    <Card padded={false} title="Immutable version lineage" subtitle="Every correction creates a new version; approval binds to a SHA-256 digest">
      <ul className="divide-y divide-line">
        {d.versions.map((v) => {
          const approved = d.approvals.find((a) => a.version === v.number);
          return (
            <li key={v.number} className="flex flex-wrap items-center gap-4 px-5 py-3">
              <div className="flex items-center gap-2"><GitBranch className="h-4 w-4 text-subtle" /><span className="font-semibold text-fg">v{v.number}</span></div>
              <Badge>{v.role}</Badge>
              {v.outcome && <OutcomeBadge outcome={v.outcome} />}
              {approved && <Badge tone="emerald">approved by {approved.approver}</Badge>}
              <Mono className="ml-auto">{short(v.sha256, 16)}</Mono>
              <span className="w-40 text-right text-xs text-subtle">{stamp(v.created_at)}</span>
            </li>
          );
        })}
      </ul>
      {d.exports.length > 0 && (
        <div className="border-t border-line px-5 py-4">
          <div className="mb-2 text-xs font-medium uppercase tracking-wider text-subtle">Exports</div>
          {d.exports.map((e) => (
            <div key={e.id} className="flex flex-wrap items-center gap-3 py-1.5 text-sm">
              <FileDown className="h-4 w-4 text-subtle" /><span className="font-medium text-fg">{e.recipient}</span>
              <span className="text-muted">{e.purpose}</span>
              {e.fingerprinted && <Badge tone="violet">recipient fingerprint</Badge>}
              <span className="ml-auto text-xs text-subtle">{e.downloads} download(s) · {stamp(e.created_at)}</span>
              {new Date(e.expires_at).getTime() > Date.now() && (
                <Button size="sm" onClick={() => download(`/api/documents/exports/${e.id}/download`, "export")}><Download className="h-3.5 w-3.5" /></Button>
              )}
            </div>
          ))}
        </div>
      )}
    </Card>
  );
}

function Timeline({ d }: { d: DocDetail }) {
  return (
    <Card padded={false}>
      <ol className="relative px-5 py-4">
        {d.timeline.map((e) => (
          <li key={e.seq} className="relative flex gap-4 pb-4 pl-6 last:pb-0">
            <span className="absolute left-[5px] top-2 h-full w-px bg-white/[0.08]" />
            <span className={clsx("absolute left-0 top-1.5 h-[11px] w-[11px] rounded-full ring-2 ring-surface", e.outcome === "success" ? "bg-brand-500/100" : e.outcome === "raised" ? "bg-rose-400/100" : "bg-amber-400/100")} />
            <div className="flex-1">
              <div className="flex flex-wrap items-center gap-2 text-sm">
                <span className="font-medium text-fg">{e.action}</span>
                <span className="text-muted">by {e.actor}</span>
                {typeof e.details.state === "string" && <StateBadge state={e.details.state} />}
              </div>
              <div className="mt-0.5 text-xs text-subtle">#{e.seq} · {stamp(e.ts)}{e.details.reason ? ` · ${String(e.details.reason)}` : ""}</div>
            </div>
          </li>
        ))}
      </ol>
    </Card>
  );
}

function Columns({ d }: { d: DocDetail }) {
  return (
    <Card padded={false} title="Column profiling" subtitle="Each column's type is voted from sampled values, so lying headers and any column order are handled">
      <table className="w-full text-sm">
        <thead className="bg-white/[0.02] text-left font-mono text-[10.5px] font-medium uppercase tracking-[0.12em] text-subtle">
          <tr><th className="px-5 py-2.5">Header (as given)</th><th className="px-3 py-2.5">Inferred</th><th className="px-3 py-2.5">Basis</th><th className="px-3 py-2.5">Agreement</th><th className="px-3 py-2.5">Votes</th></tr>
        </thead>
        <tbody className="divide-y divide-line">
          {(d.summary.profile ?? []).map((c) => (
            <tr key={c.index}>
              <td className="px-5 py-2.5"><Mono>{c.column}</Mono></td>
              <td className="px-3 py-2.5">{c.inferred ? <EntityChip type={c.inferred} /> : <Badge>kept</Badge>}</td>
              <td className="px-3 py-2.5 text-fg2">{c.basis}</td>
              <td className="px-3 py-2.5 tabular-nums">{(c.agreement * 100).toFixed(0)}% of {c.sampled}</td>
              <td className="px-3 py-2.5 text-xs text-muted">{Object.entries(c.votes).map(([k, n]) => `${prettyType(k)} ${n}`).join(", ") || "–"}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </Card>
  );
}

function ApproveModal({ open, onClose, d, onDone }: { open: boolean; onClose: () => void; d: DocDetail; onDone: () => void }) {
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const v = d.versions.find((x) => x.number === d.current_version);
  return (
    <Modal open={open} onClose={onClose} title="Approve release" footer={<>
      <Button variant="ghost" onClick={onClose}>Cancel</Button>
      <Button variant="success" loading={busy} onClick={async () => {
        setBusy(true); setErr("");
        try { await api.post(`/api/documents/${d.id}/approve`, { note }); onClose(); onDone(); } catch (e) { setErr(e instanceof Error ? e.message : "Failed"); } finally { setBusy(false); }
      }}>Approve v{d.current_version}</Button>
    </>}>
      <p className="text-sm text-fg2">The approval binds to this exact version. If the stored bytes ever change, export is blocked.</p>
      <div className="mt-3 rounded-lg bg-white/[0.02] px-3 py-2"><Mono>sha256 {v?.sha256}</Mono></div>
      <div className="mt-3"><Field label="Note (optional)"><input className={inputCls} value={note} onChange={(e) => setNote(e.target.value)} maxLength={500} /></Field></div>
      {err && <div className="mt-3"><Alert>{err}</Alert></div>}
    </Modal>
  );
}

function ExportModal({ open, onClose, d, onDone }: { open: boolean; onClose: () => void; d: DocDetail; onDone: () => void }) {
  const [recipient, setRecipient] = useState("");
  const [purpose, setPurpose] = useState(d.purpose);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const [diag, setDiag] = useState<{ outcome: string; checks: { name: string; status: string; issues: number }[] } | null>(null);
  return (
    <Modal open={open} onClose={onClose} title="Download protected file" footer={<>
      <Button variant="ghost" onClick={onClose}>Cancel</Button>
      <Button variant="primary" loading={busy} disabled={recipient.trim().length < 2} onClick={async () => {
        setBusy(true); setErr(""); setDiag(null);
        try {
          const r = await api.post<{ id: string }>(`/api/documents/${d.id}/exports`, { recipient, purpose });
          await download(`/api/documents/exports/${r.id}/download`, "export");
          onClose(); onDone();
        } catch (e: any) {
          setErr(e instanceof Error ? e.message : "Failed");
          if (e?.data?.detail?.verification) {
            setDiag(e.data.detail.verification);
          }
        } finally { setBusy(false); }
      }}>Download</Button>
    </>}>
      <p className="text-sm text-fg2">
        {d.policy === "research"
          ? "Research exports can contain recipient-specific surrogates for leak tracing. Download a protected copy for each recipient; original files do not carry these fingerprints."
          : "The approved version is exported unchanged. The link expires in 10 minutes."}
      </p>
      <div className="mt-3 space-y-3">
        <fieldset>
          <legend className="mb-1.5 text-xs font-medium text-fg2">Who is it for?</legend>
          <div className="mb-2 flex flex-wrap gap-1.5">
            {["Internal team", "Research partner", "Insurer / TPA", "Journal submission"].map((r) => (
              <button key={r} type="button" aria-pressed={recipient === r} onClick={() => setRecipient(r)}
                className={clsx("rounded-full px-3 py-1 text-xs ring-1 ring-inset transition", recipient === r ? "bg-brand-500/20 text-brand-100 ring-brand-400/40" : "text-fg2 ring-white/10 hover:bg-white/[0.05]")}>{r}</button>
            ))}
          </div>
          <input aria-label="Recipient" className={inputCls} value={recipient} onChange={(e) => setRecipient(e.target.value)} maxLength={200} placeholder="Or type a name, e.g. Cardiology research group B" />
        </fieldset>
        <Field label="Purpose"><input className={inputCls} value={purpose} maxLength={300} onChange={(e) => setPurpose(e.target.value)} /></Field>
      </div>
      {err && (
        <div className="mt-3 space-y-2">
          <Alert>{err}</Alert>
          {diag && (
            <div className="rounded-lg border border-red-500/30 bg-red-950/20 p-3 text-xs">
              <div className="font-semibold text-red-200">Verification Breakdown ({diag.outcome})</div>
              <div className="mt-2 divide-y divide-white/5 space-y-1">
                {diag.checks.map((check) => (
                  <div key={check.name} className="flex items-center justify-between pt-1">
                    <span className="font-mono text-fg2">{check.name}</span>
                    <span className={clsx("font-medium", check.status === "passed" ? "text-emerald-400" : "text-red-400")}>
                      {check.status === "passed" ? "PASSED" : `${check.status.toUpperCase()} (${check.issues} finding${check.issues === 1 ? "" : "s"})`}
                    </span>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      )}
    </Modal>
  );
}

function ShredModal({ open, onClose, d, onDone }: { open: boolean; onClose: () => void; d: DocDetail; onDone: () => void }) {
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  return (
    <Modal open={open} onClose={onClose} title={`Delete ${d.name}?`} footer={<>
      <Button variant="ghost" onClick={onClose}>Cancel</Button>
      <Button variant="danger" loading={busy} onClick={async () => {
        setBusy(true); setErr("");
        try { await api.post(`/api/documents/${d.id}/shred`, { reason }); onClose(); onDone(); } catch (e) { setErr(e instanceof Error ? e.message : "Failed"); } finally { setBusy(false); }
      }}>Delete permanently</Button>
    </>}>
      <p className="text-[13.5px] leading-relaxed text-fg2">This removes the original, protected versions and exports stored in this workspace, along with their live encryption keys. The audit trail is kept. Copies already downloaded or stored in older backups are outside this deletion. This cannot be undone.</p>
      <div className="mt-4"><Field label="Reason (optional, kept in the audit trail)"><input className={inputCls} value={reason} maxLength={200} onChange={(e) => setReason(e.target.value)} placeholder="e.g. Patient erasure request" /></Field></div>
      {err && <div className="mt-3"><Alert>{err}</Alert></div>}
    </Modal>
  );
}
