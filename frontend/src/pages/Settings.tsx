import clsx from "clsx";
import { Sparkles, Trash2 } from "../components/icons";
import { useCallback, useEffect, useState } from "react";
import { Alert, Button, Card, PageHeader, Spinner, inputCls } from "../components/ui";
import { api } from "../lib/api";
import { useAuth } from "../lib/auth";
import { AppearanceSettings } from "../lib/theme";
import { ROLE_LABEL } from "../lib/entities";
import type { Workspace } from "../lib/types";

function Toggle({ on, onChange, disabled, label }: { on: boolean; onChange: (v: boolean) => void; disabled?: boolean; label: string }) {
  return (
    <button type="button" role="switch" aria-label={label} aria-checked={on} disabled={disabled} onClick={() => onChange(!on)}
      className={clsx("relative h-6 w-11 shrink-0 rounded-full transition disabled:opacity-50", on ? "bg-brand-500" : "bg-white/10")}>
      <span className={clsx("absolute top-0.5 h-5 w-5 rounded-full bg-white shadow transition", on ? "left-[22px]" : "left-0.5")} />
    </button>
  );
}

function Setting({ title, text, children }: { title: string; text: string; children: React.ReactNode }) {
  return (
    <div className="flex items-start justify-between gap-4 py-3 first:pt-0 last:pb-0">
      <div>
        <div className="text-[14px] font-medium text-fg">{title}</div>
        <div className="mt-1 max-w-xl text-[13px] leading-relaxed text-muted">{text}</div>
      </div>
      {children}
    </div>
  );
}

export default function Settings() {
  const { me, can, refresh } = useAuth();
  const editable = can("manage_users");
  const [ws, setWs] = useState<Workspace | null>(null);
  const [name, setName] = useState("");
  const [msg, setMsg] = useState<{ tone: "emerald" | "rose"; text: string } | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [loadError, setLoadError] = useState("");

  const load = useCallback(async () => {
    try { const w = await api.get<Workspace>("/api/workspace"); setWs(w); setLoadError(""); return w; }
    catch (e) { setLoadError(e instanceof Error ? e.message : "Could not load settings"); return null; }
  }, []);
  useEffect(() => {
    void load().then((w) => { if (w) setName(w.name); });
  }, [load]);

  useEffect(() => {
    if (!ws?.samples_loading) return;
    const timer = setInterval(load, 2000);
    return () => clearInterval(timer);
  }, [ws?.samples_loading, load]);

  const save = async (body: Partial<Workspace>, label: string) => {
    setBusy(label);
    setMsg(null);
    try {
      const saved = await api.post<Workspace>("/api/workspace", body);
      setWs(saved);
      if (body.name) { setName(saved.name); await refresh(); }
      setMsg({ tone: "emerald", text: "Saved." });
    } catch (e) {
      setMsg({ tone: "rose", text: e instanceof Error ? e.message : "Could not save" });
    } finally {
      setBusy(null);
    }
  };

  if (!ws && loadError) return <Alert>{loadError} <Button onClick={() => load().then((w) => { if (w) setName(w.name); })}>Try again</Button></Alert>;
  if (!ws) return <Spinner />;

  return (
    <div className="settings-page">
      <PageHeader title="Settings" description="Manage your workspace and preferences." />
      {loadError && <div className="mb-4"><Alert>{loadError}</Alert></div>}
      {msg && <div className="mb-4"><Alert tone={msg.tone}>{msg.text}</Alert></div>}
      <div className="settings-grid">
          <Card title="Your profile">
            <dl className="grid gap-3 sm:grid-cols-2 text-sm">
              <div><dt className="text-muted">Name</dt><dd className="mt-1 font-medium text-fg">{me?.name}</dd></div>
              <div><dt className="text-muted">Email</dt><dd className="mt-1 break-all font-medium text-fg">{me?.email}</dd></div>
              <div><dt className="text-muted">Role</dt><dd className="mt-1 font-medium text-fg">{ROLE_LABEL[me?.role ?? ""] ?? me?.role}</dd></div>
            </dl>
          </Card>
          <Card title="Appearance"><AppearanceSettings /></Card>
          <Card title="Workspace">
            <label htmlFor="workspace-name" className="block text-xs font-medium text-fg2">Name</label>
            <div className="mt-1.5 flex gap-2">
              <input id="workspace-name" className={inputCls} value={name} onChange={(e) => setName(e.target.value)} disabled={!editable} maxLength={120} />
              {editable && <Button loading={busy === "name"} disabled={busy !== null || name.trim().length < 2 || name === ws.name} onClick={() => save({ name }, "name")}>Save</Button>}
            </div>
            <div className="mt-3 text-xs text-subtle">{ws.members} active member{ws.members === 1 ? "" : "s"} · {ws.documents} record{ws.documents === 1 ? "" : "s"}</div>
          </Card>

          <Card title="Sample records">
            {ws.samples_loading && <div className="mb-3"><Alert tone="blue">Adding samples. You can cancel at any time.</Alert></div>}
            {ws.samples_error && <div className="mb-3"><Alert>Could not add samples. Clear the sample load and try again.</Alert></div>}
            <div className="flex flex-col items-start gap-3">
              <div className="text-[13px] leading-relaxed text-muted">
                Six synthetic records for testing. They contain no real patient data.
              </div>
              {editable && (ws.sample_documents > 0 || ws.samples_loading || ws.samples_error ? (
                <Button variant="ghost" className="text-rose-300 hover:bg-rose-400/10" loading={busy === "rm"} disabled={busy !== null}
                  onClick={async () => { setBusy("rm"); try { const r = await api.post<{ removed: number }>("/api/workspace/samples/remove"); setMsg({ tone: "emerald", text: `Removed ${r.removed} sample records.` }); await load(); } catch (e) { setMsg({ tone: "rose", text: e instanceof Error ? e.message : "Could not remove samples" }); } finally { setBusy(null); } }}>
                  <Trash2 className="h-4 w-4" /> {ws.samples_loading ? "Cancel and remove samples" : ws.samples_error ? "Clear sample load" : `Remove ${ws.sample_documents}`}
                </Button>
              ) : (
                <Button loading={busy === "add"} disabled={busy !== null}
                  onClick={async () => { setBusy("add"); try { await api.post("/api/workspace/samples"); setMsg({ tone: "emerald", text: "Samples are being added to Documents." }); await load(); } catch (e) { setMsg({ tone: "rose", text: e instanceof Error ? e.message : "Could not add samples" }); } finally { setBusy(null); } }}>
                  <Sparkles className="h-4 w-4" /> Add samples
                </Button>
              ))}
            </div>
          </Card>
          <Card className="settings-security" title="Release and access">
            <div className="divide-y divide-line">
              <Setting title="Require a second approver"
                text="Uploaders cannot approve their own records.">
                <Toggle label="Require a second person to approve releases" on={ws.dual_control} disabled={!editable || busy !== null} onChange={(v) => save({ dual_control: v }, "dual")} />
              </Setting>
              <Setting title="Confirm password for originals and deletion"
                text="Required to view originals or findings, or delete a record. Lasts five minutes.">
                <Toggle label="Confirm password before accessing originals or deleting records" on={ws.stepup_required} disabled={!editable || busy !== null} onChange={(v) => save({ stepup_required: v }, "stepup")} />
              </Setting>
            </div>
          </Card>
      </div>
    </div>
  );
}
