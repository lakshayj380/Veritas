import clsx from "clsx";
import { ArrowRight, CheckCircle2, ClipboardCheck, Download, FileStack, ScanLine, ShieldAlert, Sparkles, UserPlus } from "../components/icons";
import { Fragment, useCallback, useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { Uploader } from "../components/Upload";
import { Alert, Button, Card, PageHeader, Spinner, StateBadge } from "../components/ui";
import { api, ApiError } from "../lib/api";
import { useAuth } from "../lib/auth";
import { KIND_LABEL, ago } from "../lib/format";
import type { DocRow, Workspace } from "../lib/types";
import { KIND_ICON } from "../lib/document-icons";

const STAGES = [
  { label: "Scanning", states: ["RECEIVED", "PROCESSING", "PROTECTING"], tone: "brand" },
  { label: "Needs your review", states: ["REVIEW_PENDING", "HITL_PENDING"], tone: "amber" },
  { label: "Ready to approve", states: ["AWAITING_APPROVAL"], tone: "violet" },
  { label: "Released", states: ["APPROVED_FOR_EXPORT"], tone: "emerald" },
];
const TONE: Record<string, string> = {
  brand: "text-brand-200 ring-brand-400/40 bg-brand-400/10", amber: "text-amber-200 ring-amber-400/40 bg-amber-400/10",
  violet: "text-violet-200 ring-violet-400/40 bg-violet-400/10", emerald: "text-emerald-200 ring-emerald-400/40 bg-emerald-400/10",
};

interface OverviewData {
  states: Record<string, { count: number; first_id: string; created_at: string }>;
  recent: DocRow[];
}

function summarize(records: DocRow[]): OverviewData {
  const states: OverviewData["states"] = {};
  for (const record of records) {
    const current = states[record.state];
    if (current) current.count++;
    else states[record.state] = { count: 1, first_id: record.id, created_at: record.created_at };
  }
  return { states, recent: records.slice(0, 7) };
}

function firstName(name?: string) {
  return (name ?? "").split(" ").find((w) => !w.endsWith(".")) ?? "";
}

function greeting() {
  const h = new Date().getHours();
  return h < 12 ? "Good morning" : h < 17 ? "Good afternoon" : "Good evening";
}

export default function Overview() {
  const { me, can } = useAuth();
  const [docs, setDocs] = useState<OverviewData | null>(null);
  const [ws, setWs] = useState<Workspace | null>(null);
  const [error, setError] = useState("");
  const [workspaceError, setWorkspaceError] = useState("");
  const docsInFlight = useRef(false);
  const workspaceInFlight = useRef(false);

  const load = useCallback(() => {
    if (!docsInFlight.current) {
      docsInFlight.current = true;
      void (can("list_documents") ? api.get<OverviewData>("/api/documents/overview").catch((error: unknown) => {
          if (error instanceof ApiError && error.status === 404) return api.get<DocRow[]>("/api/documents").then(summarize);
          throw error;
        }) : Promise.resolve({ states: {}, recent: [] }))
          .then((records) => { setDocs(records); setError(""); })
          .catch((e) => setError(e instanceof Error ? e.message : "Could not load your records"))
          .finally(() => { docsInFlight.current = false; });
    }
    if (!workspaceInFlight.current) {
      workspaceInFlight.current = true;
      void api.get<Workspace>("/api/workspace")
          .then((workspace) => { setWs(workspace); setWorkspaceError(""); })
          .catch((e) => setWorkspaceError(e instanceof Error ? e.message : "Could not load workspace settings"))
          .finally(() => { workspaceInFlight.current = false; });
    }
  }, [can]);
  useEffect(() => {
    load();
    const refresh = () => { if (!document.hidden) void load(); };
    const t = setInterval(refresh, 15000);
    document.addEventListener("visibilitychange", refresh);
    return () => { clearInterval(t); document.removeEventListener("visibilitychange", refresh); };
  }, [load]);

  if (error && !docs) return <Alert>{error} <Button onClick={load}>Try again</Button></Alert>;
  if (!docs) return <Spinner />;
  if (docs.recent.length === 0) return <>{(error || workspaceError) && <div className="mb-4"><Alert>{error || workspaceError} <Button onClick={load}>Try again</Button></Alert></div>}<Welcome name={firstName(me?.name)} ws={ws} canUpload={can("upload")} canTeam={can("manage_users")} canPlayground={can("playground")} onUploaded={load} /></>;

  const by = (states: string[]) => {
    const matching = states.map((state) => docs.states[state]).filter(Boolean);
    return { count: matching.reduce((n, state) => n + state.count, 0),
      first: matching.sort((a, b) => b.created_at.localeCompare(a.created_at))[0]?.first_id };
  };
  const review = by(["REVIEW_PENDING", "HITL_PENDING"]);
  const approve = by(["AWAITING_APPROVAL"]);
  const released = by(["APPROVED_FOR_EXPORT"]);

  return (
    <>
      {error && <div className="mb-4"><Alert>{error} Showing the last loaded records.</Alert></div>}
      {workspaceError && <div className="mb-4"><Alert>{workspaceError} <Button onClick={load}>Try again</Button></Alert></div>}
      <PageHeader eyebrow={me?.tenant_name} title={`${greeting()}, ${firstName(me?.name)}`}
        description="Here is what needs you, and where every record is right now."
        actions={can("playground") && <Link to="/playground/text"><span className="inline-flex h-9 items-center gap-2 rounded-lg bg-white/[0.04] px-3.5 text-[13px] font-medium text-fg ring-1 ring-inset ring-white/10 hover:bg-white/[0.08]"><ScanLine className="h-4 w-4" />Try live analysis</span></Link>} />

      <div className="grid gap-4 md:grid-cols-3">
        <ActionCard icon={<ClipboardCheck className="h-5 w-5" />} tone="amber" count={review.count} title={can("review") ? "Needs your review" : "Needs review"}
          text={review.count ? can("review") ? "Check detections that need a human decision." : "A reviewer or privacy officer can check these records." : "Nothing waiting for review."} to={review.first ? `/${can("review") ? "review" : "documents"}/${review.first}` : undefined} cta={can("review") ? "Start reviewing" : "View record"} />
        <ActionCard icon={<CheckCircle2 className="h-5 w-5" />} tone="violet" count={approve.count} title="Ready to approve"
          text={approve.count ? "Checks passed. A privacy officer can approve release." : "No records waiting for approval."} to={approve.first ? `/documents/${approve.first}` : undefined} cta={can("approve") ? "Review release" : "View status"} />
        <ActionCard icon={<Download className="h-5 w-5" />} tone="emerald" count={released.count} title="Released"
          text={released.count ? "Protected files approved for release." : "Approved records appear here."} to={released.first ? `/documents/${released.first}` : undefined} cta={can("export") ? "Download" : "View record"} />
      </div>

      <Card className="mt-6" kicker="Pipeline" title="Where every record is right now"
        action={<span className="text-xs text-muted">Updates automatically</span>}>
        <div className="grid grid-cols-2 gap-4 lg:flex lg:items-center">
          {STAGES.map((s, i) => {
            const n = by(s.states).count;
            return (
              <Fragment key={s.label}>
                <div className="flex min-w-0 flex-1 items-center gap-3">
                  <div className={clsx("flex h-12 w-12 shrink-0 items-center justify-center rounded-xl font-mono text-lg font-semibold ring-1 ring-inset", n ? TONE[s.tone] : "bg-white/[0.02] text-subtle ring-white/[0.06]")}>{n}</div>
                  <div className="min-w-0">
                    <div className="kicker text-[9.5px]">Step {i + 1}</div>
                    <div className={clsx("truncate text-[13px] font-medium", n ? "text-fg" : "text-muted")}>{s.label}</div>
                  </div>
                </div>
                {i < STAGES.length - 1 && <div className="mx-3 hidden h-px w-10 shrink-0 lg:block bg-gradient-to-r from-line-strong to-transparent lg:w-16" />}
              </Fragment>
            );
          })}
        </div>
      </Card>

      <div className={clsx("mt-6 grid gap-6", can("upload") && "xl:grid-cols-[1fr_1.6fr]")}>
        {can("upload") && (
          <Card className="overview-upload-card" kicker="Upload" title="Protect more records">
            <Uploader compact onUploaded={load} />
          </Card>
        )}
        <Card kicker="Activity" title="Recent records" padded={false} action={<Link to="/documents?view=all" className="text-xs font-medium text-brand-300 hover:text-brand-200">View all</Link>}>
          <ul className="divide-y divide-line">
            {docs.recent.map((d) => {
              const Icon = KIND_ICON[d.kind] ?? FileStack;
              return (
                <li key={d.id}>
                  <Link to={`/documents/${d.id}`} className="flex flex-wrap items-center gap-3 px-4 py-3 transition hover:bg-white/[0.02]">
                    <span className="rounded-lg bg-white/[0.04] p-2 text-muted ring-1 ring-inset ring-white/[0.06]"><Icon className="h-4 w-4" /></span>
                    <div className="min-w-0 flex-1">
                      <div className="truncate text-[13.5px] font-medium text-fg">{d.name}</div>
                      <div className="text-xs text-subtle">{KIND_LABEL[d.kind]} · {d.findings} identifiers found</div>
                    </div>
                    <StateBadge state={d.state} />
                    <span className="w-20 text-right font-mono text-[11px] text-subtle">{ago(d.updated_at)}</span>
                  </Link>
                </li>
              );
            })}
          </ul>
        </Card>
      </div>
    </>
  );
}

function ActionCard({ icon, tone, count, title, text, to, cta }: { icon: React.ReactNode; tone: string; count: number; title: string; text: string; to?: string; cta: string }) {
  const body = (
    <div className={clsx("group relative h-full overflow-hidden rounded-2xl border bg-surface/80 p-5 shadow-card transition",
      count ? "border-line hover:border-line-strong" : "border-line opacity-80")}>
      <div className="flex items-start justify-between">
        <span className={clsx("rounded-xl p-2.5 ring-1 ring-inset", count ? TONE[tone] : "bg-white/[0.03] text-subtle ring-white/[0.06]")}>{icon}</span>
        <span className={clsx("font-mono text-3xl font-semibold tabular-nums", count ? "text-fg" : "text-subtle")}>{count}</span>
      </div>
      <div className="mt-4 text-[14px] font-semibold text-fg">{title}</div>
      <div className="mt-1 text-[13px] text-muted">{text}</div>
      {count > 0 && to && <div className="mt-4 inline-flex items-center gap-1.5 text-[13px] font-medium text-brand-300 group-hover:text-brand-200">{cta} <ArrowRight className="h-4 w-4 transition group-hover:translate-x-0.5" /></div>}
    </div>
  );
  return count > 0 && to ? <Link to={to}>{body}</Link> : body;
}

function Welcome({ name, ws, canUpload, canTeam, canPlayground, onUploaded }: { name: string; ws: Workspace | null; canUpload: boolean; canTeam: boolean; canPlayground: boolean; onUploaded: () => void }) {
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const steps = [
    { n: "1", t: "Upload a record", d: "Notes, PDFs, scans, forms, spreadsheets, FHIR or HL7. English, Hindi and mixed-language records." },
    { n: "2", t: "Review what we found", d: "Names, phones, Aadhaar, ABHA, addresses and more, each with the reason it was flagged." },
    { n: "3", t: "Approve and download", d: "An independent check re-reads the protected file before you can release it." },
  ];
  return (
    <div className="mx-auto max-w-[980px] animate-fadeUp">
      <div className="relative overflow-hidden rounded-3xl border border-line bg-surface/80 px-5 py-7 sm:px-8 sm:py-10 shadow-card">
        <div className="grid-dots pointer-events-none absolute inset-0 opacity-50 [mask-image:radial-gradient(ellipse_at_top_right,black,transparent_70%)]" />
        <div className="pointer-events-none absolute -right-24 -top-24 h-72 w-72 rounded-full bg-brand-500/15 blur-3xl" />
        <div className="relative">
          <div className="kicker text-brand-300/90">Welcome{ws ? ` to ${ws.name}` : ""}</div>
          <h1 className="mt-2 text-[28px] font-semibold tracking-tight text-fg">{canUpload ? `Let's protect your first record${name ? `, ${name}` : ""}.` : `Welcome${name ? `, ${name}` : ""}.`}</h1>
          <p className="mt-2 max-w-xl text-[14px] leading-relaxed text-muted">
            No records are visible to you yet. Records stay within your workspace and access follows each member's role.
          </p>
          <div className="mt-8 grid gap-4 md:grid-cols-3">
            {steps.map((s) => (
              <div key={s.n} className="rounded-2xl border border-line bg-white/[0.02] p-4">
                <div className="flex h-7 w-7 items-center justify-center rounded-lg bg-brand-500/15 font-mono text-xs font-semibold text-brand-200 ring-1 ring-inset ring-brand-400/30">{s.n}</div>
                <div className="mt-3 text-[14px] font-semibold text-fg">{s.t}</div>
                <div className="mt-1 text-[12.5px] leading-relaxed text-muted">{s.d}</div>
              </div>
            ))}
          </div>
        </div>
      </div>

      {canUpload && <div className="mt-6"><Card kicker="Step 1" title="Upload a record"><Uploader onUploaded={onUploaded} /></Card></div>}

      <div className="mt-6 grid gap-4 md:grid-cols-3">
        {canPlayground && <Link to="/playground/text" className="group rounded-2xl border border-line bg-surface/80 p-5 transition hover:border-line-strong">
          <ScanLine className="h-5 w-5 text-cyan-300" />
          <div className="mt-3 text-[14px] font-semibold text-fg">Try without uploading</div>
          <div className="mt-1 text-[12.5px] text-muted">Paste text into Live analysis. Nothing is saved.</div>
        </Link>}
        {canTeam && (
          <Link to="/team" className="group rounded-2xl border border-line bg-surface/80 p-5 transition hover:border-line-strong">
            <UserPlus className="h-5 w-5 text-violet-300" />
            <div className="mt-3 text-[14px] font-semibold text-fg">Invite your team</div>
            <div className="mt-1 text-[12.5px] text-muted">Add reviewers, clinicians and auditors, each with the right access.</div>
          </Link>
        )}
        {canTeam && (
          <button disabled={loading || !ws || ws.samples_loading} onClick={async () => { setLoading(true); setError(""); try { await api.post("/api/workspace/samples"); onUploaded(); } catch (e) { setError(e instanceof Error ? e.message : "Could not add samples"); } finally { setLoading(false); } }}
            className="group rounded-2xl border border-dashed border-line-strong bg-transparent p-5 text-left transition hover:border-brand-400/50">
            <Sparkles className="h-5 w-5 text-brand-300" />
            <div className="mt-3 text-[14px] font-semibold text-fg">{loading || ws?.samples_loading ? "Adding sample records…" : "Explore with sample records"}</div>
            <div className="mt-1 text-[12.5px] text-muted">Six clearly labelled synthetic records. Remove them anytime in Settings.</div>
          </button>
        )}
      </div>
      {error && <div className="mt-4"><Alert>{error}</Alert></div>}
      <div className="mt-8 flex items-center justify-center gap-2 text-xs text-subtle"><ShieldAlert className="h-3.5 w-3.5" /> All processing happens on this server. No generative AI is used.</div>
    </div>
  );
}
