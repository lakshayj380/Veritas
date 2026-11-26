import clsx from "clsx";
import { Bell, Check, Database, Fingerprint, Link2, Search, ShieldAlert, ShieldCheck, Users } from "../components/icons";
import { useCallback, useEffect, useState } from "react";
import { Alert, Badge, Button, Card, Empty, Field, Mono, PageHeader, Spinner, Tabs, inputCls } from "../components/ui";
import { api } from "../lib/api";
import { useAuth } from "../lib/auth";
import { ROLE_LABEL } from "../lib/entities";
import { stamp, short } from "../lib/format";

type Tab = "alerts" | "audit" | "drill" | "trace" | "access";

export default function Security() {
  const { can } = useAuth();
  const [tab, setTab] = useState<Tab>(can("view_alerts") ? "alerts" : "audit");
  const tabs = [
    can("view_alerts") && { key: "alerts" as Tab, label: "Alerts" },
    { key: "audit" as Tab, label: "Audit trail" },
    can("breach_drill") && { key: "drill" as Tab, label: "Breach drill" },
    can("trace_leak") && { key: "trace" as Tab, label: "Leak tracing" },
    { key: "access" as Tab, label: "Access model" },
  ].filter(Boolean) as { key: Tab; label: string }[];
  return (
    <>
      <PageHeader eyebrow="Security centre" title="Assume breach. Detect it, limit it, trace it."
        description="Tamper-evident evidence, decoy records, a live breach drill against the real storage, and leak attribution for released files." />
      <Tabs value={tab} onChange={setTab} tabs={tabs} />
      <div className="mt-5">
        {tab === "alerts" && <Alerts />}
        {tab === "audit" && <Audit />}
        {tab === "drill" && <Drill />}
        {tab === "trace" && <Trace />}
        {tab === "access" && <Access />}
      </div>
    </>
  );
}

interface AlertRow { id: string; ts: string; severity: string; rule: string; actor: string; target: string; details: Record<string, unknown>; acknowledged: boolean; acknowledged_by: string | null }

const RULES: Record<string, string> = {
  honeytoken_access: "Decoy patient record accessed",
  export_rate: "Unusual export volume",
  download_rate: "Unusual download volume",
  original_rate: "Repeated original downloads",
  integrity_mismatch: "Approved version changed on disk",
};

function Alerts() {
  const [rows, setRows] = useState<AlertRow[] | null>(null);
  const [error, setError] = useState("");
  const load = useCallback(() => api.get<AlertRow[]>("/api/security/alerts").then((r) => { setRows(r); setError(""); }).catch((e) => setError(e.message)), []);
  useEffect(() => {
    void load();
  }, [load]);
  if (error) return <Alert>{error} <Button onClick={load}>Try again</Button></Alert>;
  if (!rows) return <Spinner />;
  return (
    <Card padded={false} title="Security alerts" subtitle="Raised automatically; acknowledging is itself audited">
      {rows.length === 0 ? (
        <Empty icon={<Bell className="h-5 w-5" />} title="No alerts">
          Demo tip: open the decoy record <span className="font-medium">vip_admission_note.txt</span> to watch a honeytoken alert fire.
        </Empty>
      ) : (
        <ul className="divide-y divide-line">
          {rows.map((a) => (
            <li key={a.id} className="flex flex-wrap items-center gap-4 px-5 py-3.5">
              <span className={clsx("rounded-lg p-2", a.severity === "high" ? "bg-rose-400/10 text-rose-300" : "bg-amber-400/10 text-amber-600")}><ShieldAlert className="h-4 w-4" /></span>
              <div className="min-w-0 flex-1">
                <div className="flex items-center gap-2 text-sm font-medium text-fg">{RULES[a.rule] ?? a.rule}
                  <Badge tone={a.severity === "high" ? "rose" : "amber"}>{a.severity}</Badge></div>
                <div className="text-xs text-muted">
                  {a.actor} · {String(a.details.action ?? a.details.message ?? "")} · target <Mono>{a.target.slice(0, 8)}</Mono> · {stamp(a.ts)}
                </div>
              </div>
              {a.acknowledged ? <Badge tone="emerald"><Check className="h-3 w-3" /> acknowledged by {a.acknowledged_by}</Badge> : (
                <Button size="sm" onClick={async () => { await api.post(`/api/security/alerts/${a.id}/ack`); void load(); }}>Acknowledge</Button>
              )}
            </li>
          ))}
        </ul>
      )}
    </Card>
  );
}

interface Ev { seq: number; ts: string; actor: string; role: string; action: string; target: string; outcome: string; details: Record<string, unknown>; hash: string; prev_hash: string }

function Audit() {
  const [data, setData] = useState<{ total: number; events: Ev[] } | null>(null);
  const [error, setError] = useState("");
  const [attempt, setAttempt] = useState(0);
  const [check, setCheck] = useState<{ valid: boolean; events: number; broken_at?: number; reason?: string; head?: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const [filter, setFilter] = useState("");
  useEffect(() => {
    let active = true;
    setData(null); setError("");
    api.get<{ total: number; events: Ev[] }>(`/api/security/audit?limit=200${filter ? `&action=${encodeURIComponent(filter)}` : ""}`).then((r) => { if (active) setData(r); }).catch((e) => { if (active) setError(e.message); });
    return () => { active = false; };
  }, [filter, attempt]);
  const verify = async () => {
    setBusy(true);
    try {
      setCheck(await api.get("/api/security/audit/verify"));
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not verify the audit chain");
    } finally {
      setBusy(false);
    }
  };
  return (
    <div className="space-y-5">
      <Card>
        <div className="flex flex-wrap items-center gap-4">
          <div className="rounded-lg bg-brand-500/10 p-2.5 text-brand-300"><Link2 className="h-5 w-5" /></div>
          <div className="min-w-0 flex-1">
            <div className="text-sm font-semibold text-fg">Hash-chained, append-only audit log</div>
            <div className="text-xs text-muted">Each event stores SHA-256(previous hash ‖ event). Editing, deleting or reordering any event breaks every later link.</div>
          </div>
          {check && (check.valid
            ? <Badge tone="emerald"><ShieldCheck className="h-3.5 w-3.5" /> Chain intact · {check.events} events</Badge>
            : <Badge tone="rose">Broken at event #{check.broken_at}: {check.reason}</Badge>)}
          <Button variant="primary" loading={busy} onClick={verify}>Verify chain now</Button>
        </div>
      </Card>
      <Card padded={false} title={`Events · ${data?.total ?? "…"}`} subtitle="Identifiers in event details are scrubbed before they are written"
        action={<select className="rounded-md border-0 bg-white/[0.05] px-2 py-1 text-xs text-fg2" value={filter} onChange={(e) => setFilter(e.target.value)}>
          <option value="">All actions</option><option value="auth">Authentication</option><option value="document">Documents</option>
          <option value="review">Review</option><option value="export">Exports</option><option value="security">Security</option><option value="playground">Playground</option>
        </select>}>
        {error ? <Alert>{error} <Button onClick={() => setAttempt((n) => n + 1)}>Try again</Button></Alert> : !data ? <Spinner /> : (
          <div className="max-h-[60vh] overflow-auto">
            <table className="w-full text-sm">
              <thead className="sticky top-0 bg-white/[0.02] text-left font-mono text-[10.5px] font-medium uppercase tracking-[0.12em] text-subtle">
                <tr><th className="px-5 py-2.5">#</th><th className="px-3 py-2.5">Time</th><th className="px-3 py-2.5">Actor</th><th className="px-3 py-2.5">Action</th><th className="px-3 py-2.5">Outcome</th><th className="px-3 py-2.5">Details</th><th className="px-5 py-2.5">Hash</th></tr>
              </thead>
              <tbody className="divide-y divide-line">
                {data.events.map((e) => (
                  <tr key={e.seq} className="align-top">
                    <td className="px-5 py-2 tabular-nums text-subtle">{e.seq}</td>
                    <td className="whitespace-nowrap px-3 py-2 text-xs text-muted">{stamp(e.ts)}</td>
                    <td className="px-3 py-2"><div className="text-fg">{e.actor}</div><div className="text-xs text-subtle">{ROLE_LABEL[e.role] ?? e.role}</div></td>
                    <td className="px-3 py-2"><Mono className="text-fg2">{e.action}</Mono></td>
                    <td className="px-3 py-2"><Badge tone={e.outcome === "success" ? "emerald" : e.outcome === "raised" ? "rose" : "amber"}>{e.outcome}</Badge></td>
                    <td className="max-w-[320px] px-3 py-2 text-xs text-muted"><span className="line-clamp-2">{Object.entries(e.details).map(([k, v]) => `${k}=${typeof v === "object" ? JSON.stringify(v) : v}`).join(" · ")}</span></td>
                    <td className="px-5 py-2"><Mono title={`prev ${e.prev_hash}`}>{short(e.hash, 12)}</Mono></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </div>
  );
}

interface DrillResult { probe_length: number; hits: Record<string, number>; total_hits: number; encrypted_files: number; samples: Record<string, unknown>; key_provider: string; explanation: string }

function Drill() {
  const [probe, setProbe] = useState("Sharma");
  const [res, setRes] = useState<DrillResult | null>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const run = async () => {
    setBusy(true);
    setErr("");
    try {
      setRes(await api.post<DrillResult>("/api/security/breach-drill", { probe }));
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Failed");
    } finally {
      setBusy(false);
    }
  };
  return (
    <div className="grid gap-6 xl:grid-cols-[380px_minmax(0,1fr)]">
      <Card title="Simulate a stolen database and disk" subtitle="Searches the real storage for plaintext: every table, the raw database file and every stored blob">
        <Field label="Search for (e.g. a patient surname from a sample)">
          <input className={inputCls} value={probe} onChange={(e) => setProbe(e.target.value)} />
        </Field>
        <Button variant="primary" className="mt-3 w-full" loading={busy} disabled={probe.length < 3} onClick={run}><Search className="h-4 w-4" /> Run breach drill</Button>
        {err && <div className="mt-3"><Alert>{err}</Alert></div>}
        <p className="mt-4 text-xs leading-relaxed text-muted">
          Sample surnames in the demo data: Sharma, Gupta, Verma, Singhania. The drill is restricted to privacy officers and admins and is itself audited.
        </p>
      </Card>
      {res ? (
        <Card title={<span className="flex items-center gap-2"><Database className="h-4 w-4 text-muted" /> What an attacker would find</span>}>
          <div className={clsx("flex items-center gap-4 rounded-xl p-5", res.total_hits === 0 ? "bg-emerald-400/10" : "bg-rose-400/10")}>
            <div className={clsx("text-4xl font-semibold tabular-nums", res.total_hits === 0 ? "text-emerald-300" : "text-rose-300")}>{res.total_hits}</div>
            <div className="text-sm">
              <div className={clsx("font-medium", res.total_hits === 0 ? "text-emerald-100" : "text-rose-100")}>plaintext matches across all storage</div>
              <div className="text-fg2">{res.encrypted_files} encrypted objects scanned · key provider {res.key_provider}</div>
            </div>
          </div>
          <div className="mt-5 grid gap-2 sm:grid-cols-2">
            {Object.entries(res.hits).map(([k, n]) => (
              <div key={k} className="flex items-center justify-between rounded-lg border border-line px-3 py-2 text-sm">
                <Mono className="text-fg2">{k}</Mono><span className={clsx("font-semibold tabular-nums", n ? "text-rose-300" : "text-emerald-600")}>{n}</span>
              </div>
            ))}
          </div>
          <div className="mt-5 text-xs font-medium uppercase tracking-wider text-subtle">Raw samples as stored</div>
          <div className="mt-2 space-y-1.5">
            {Object.entries(res.samples).map(([k, v]) => (
              <div key={k} className="flex flex-wrap gap-2 rounded-lg bg-white/[0.02] px-3 py-2"><Mono className="text-muted">{k}</Mono><Mono className="break-all text-fg">{typeof v === "string" ? v : JSON.stringify(v)}</Mono></div>
            ))}
          </div>
          <p className="mt-4 text-xs leading-relaxed text-muted">{res.explanation}</p>
        </Card>
      ) : <Card><Empty icon={<Database className="h-5 w-5" />} title="Run the drill">Results appear here.</Empty></Card>}
    </div>
  );
}

interface Candidate { export_id: string; document_id: string; recipient: string; purpose: string; created_at: string; matched_tokens: number; fingerprint_size: number; confidence: number; exact_file_match?: boolean }

function Trace() {
  const [text, setText] = useState("");
  const [res, setRes] = useState<Candidate[] | null>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const run = async (file?: File) => {
    setBusy(true);
    setErr("");
    setRes(null);
    try {
      if (file) {
        const fd = new FormData();
        fd.append("file", file);
        setRes((await api.upload<{ candidates: Candidate[] }>("/api/security/trace/file", fd)).candidates);
      } else {
        setRes((await api.post<{ candidates: Candidate[] }>("/api/security/trace", { text })).candidates);
      }
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Failed");
    } finally {
      setBusy(false);
    }
  };
  return (
    <div className="grid gap-6 xl:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
      <Card title="Trace a protected export" subtitle="Paste leaked text or upload a protected export. Original files do not contain recipient fingerprints.">
        <textarea className={clsx(inputCls, "h-48 font-mono text-xs")} value={text} onChange={(e) => setText(e.target.value)} placeholder="Paste text found outside the hospital…" />
        <div className="mt-3 flex flex-wrap gap-2">
          <Button variant="primary" loading={busy} disabled={text.length < 3} onClick={() => run()}><Fingerprint className="h-4 w-4" /> Trace text</Button>
          <label className="inline-flex h-9 cursor-pointer items-center gap-2 rounded-lg bg-surface px-3.5 text-sm font-medium text-fg2 ring-1 ring-inset ring-white/10 hover:bg-white/[0.03]">
            Upload leaked file<input type="file" className="hidden" onChange={(e) => e.target.files?.[0] && run(e.target.files[0])} />
          </label>
        </div>
        {err && <div className="mt-3"><Alert>{err}</Alert></div>}
      </Card>
      <Card title="Matching exports" padded={false}>
        {!res ? <Empty icon={<Fingerprint className="h-5 w-5" />} title="No trace run yet" /> : res.length === 0 ? (
          <Empty title="No export matches">No matching fingerprint was found. Check that this is a protected research export created in this workspace; original files cannot be traced this way.</Empty>
        ) : (
          <ul className="divide-y divide-line">
            {res.map((c, i) => (
              <li key={c.export_id} className="px-5 py-3.5">
                <div className="flex items-center justify-between">
                  <div className="text-sm font-medium text-fg">{c.recipient}</div>
                  <Badge tone={i === 0 ? "rose" : "slate"}>{(c.confidence * 100).toFixed(0)}% of fingerprint</Badge>
                </div>
                <div className="mt-0.5 text-xs text-muted">{c.purpose} · exported {stamp(c.created_at)} · {c.matched_tokens}/{c.fingerprint_size} surrogate tokens matched{c.exact_file_match ? " · exact file match" : ""}</div>
              </li>
            ))}
          </ul>
        )}
        {res && res.length > 0 && <p className="px-5 py-3 text-xs text-muted">Matches are investigative leads, not proof of who leaked a file. Identical files or shared surrogate words can match multiple recipients.</p>}
      </Card>
    </div>
  );
}

function Access() {
  const [roles, setRoles] = useState<Record<string, string[]> | null>(null);
  const [error, setError] = useState("");
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    let active = true;
    setError("");
    api.get<Record<string, string[]>>("/api/security/roles").then((r) => { if (active) setRoles(r); }).catch((e) => { if (active) setError(e.message); });
    return () => { active = false; };
  }, [attempt]);
  if (error) return <Alert>{error} <Button onClick={() => setAttempt((n) => n + 1)}>Try again</Button></Alert>;
  if (!roles) return <Spinner />;
  const stepUp = roles.step_up ?? [];
  const roleKeys = Object.keys(roles).filter((r) => r !== "step_up");
  const perms = Array.from(new Set(roleKeys.flatMap((r) => roles[r]))).sort();
  return (
    <Card padded={false} title={<span className="flex items-center gap-2"><Users className="h-4 w-4 text-muted" /> Role-based access with separation of duties</span>}
      subtitle="Enforced on the server for every request, plus per-document checks. The admin manages accounts but can never read patient originals; workspace settings can require a second approver and password confirmation for sensitive access.">
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead className="bg-white/[0.02] text-left font-mono text-[10.5px] font-medium uppercase tracking-[0.12em] text-subtle">
            <tr><th className="px-5 py-2.5">Permission</th>{roleKeys.map((r) => <th key={r} className="px-3 py-2.5 text-center">{ROLE_LABEL[r] ?? r}</th>)}</tr>
          </thead>
          <tbody className="divide-y divide-line">
            {perms.map((p) => (
              <tr key={p}>
                <td className="px-5 py-2 text-fg2">{p.replace(/_/g, " ")} {stepUp.includes(p) && <Badge tone="violet" className="ml-1">optional password check</Badge>}</td>
                {roleKeys.map((r) => <td key={r} className="px-3 py-2 text-center">{roles[r].includes(p) ? <Check className="mx-auto h-4 w-4 text-emerald-500" /> : <span className="text-subtle">–</span>}</td>)}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Card>
  );
}
