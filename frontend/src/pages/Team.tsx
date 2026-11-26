import clsx from "clsx";
import { Copy, UserPlus, Users } from "../components/icons";
import { useCallback, useEffect, useState } from "react";
import { Alert, Badge, Button, Card, Empty, Field, Modal, PageHeader, Spinner, Th, inputCls } from "../components/ui";
import { api } from "../lib/api";
import { useAuth } from "../lib/auth";
import { ROLE_LABEL } from "../lib/entities";
import { ago } from "../lib/format";

interface Member { id: string; name: string; email: string; role: string; active: boolean; created_at: string; is_you: boolean; firebase_enabled: boolean }

const ROLES = [
  { key: "clinician", does: "Uploads records and exports approved versions" },
  { key: "reviewer", does: "Decides uncertain detections on assigned records" },
  { key: "privacy_officer", does: "Approves release, original access with step-up, security centre, team" },
  { key: "auditor", does: "Reads the audit trail and alerts only" },
  { key: "admin", does: "Manages the team; can never read patient content" },
];

export default function Team() {
  const { me } = useAuth();
  const [members, setMembers] = useState<Member[] | null>(null);
  const [open, setOpen] = useState(false);
  const [err, setErr] = useState("");
  const [provision, setProvision] = useState<Member | null>(null);
  const load = useCallback(() => api.get<Member[]>("/api/users").then(setMembers).catch((e) => setErr(e.message)), []);
  useEffect(() => {
    void load();
  }, [load]);

  const update = async (m: Member, body: { role?: string; active?: boolean }) => {
    setErr("");
    try {
      await api.post(`/api/users/${m.id}`, body);
      void load();
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Update failed");
    }
  };

  return (
    <>
      <PageHeader eyebrow={me?.tenant_name} title="Team"
        description="Every member gets exactly one role. Changes apply on the member's very next request and are recorded in the audit trail."
        actions={<Button variant="primary" onClick={() => setOpen(true)}><UserPlus className="h-4 w-4" /> Add member</Button>} />
      {err && <div className="mb-4"><Alert>{err}</Alert></div>}
      <div className="grid gap-6 xl:grid-cols-[minmax(0,1fr)_340px]">
        <Card padded={false} kicker="Members" title={`${members?.length ?? "…"} people in this workspace`}>
          {!members ? <Spinner /> : members.length === 0 ? <Empty icon={<Users className="h-5 w-5" />} title="No members" /> : (
            <div className="overflow-x-auto"><table className="w-full text-sm">
              <thead className="border-b border-line"><tr><Th>Member</Th><Th>Role</Th><Th>Access</Th><Th className="text-right">Added</Th></tr></thead>
              <tbody className="divide-y divide-line">
                {members.map((m) => (
                  <tr key={m.id} className={clsx(!m.active && "opacity-50")}>
                    <td className="px-5 py-3">
                      <div className="flex items-center gap-3">
                        <div className="flex h-8 w-8 items-center justify-center rounded-full bg-white/[0.05] text-[11px] font-semibold text-fg2 ring-1 ring-inset ring-white/10">
                          {m.name.split(" ").filter((w) => !w.endsWith(".")).map((w) => w[0]).slice(0, 2).join("")}
                        </div>
                        <div className="min-w-0">
                          <div className="truncate font-medium text-fg">{m.name} {m.is_you && <Badge tone="brand" className="ml-1">you</Badge>}</div>
                          <div className="truncate text-xs text-subtle">{m.email}</div>
                          {me?.auth_provider === "firebase" && !m.firebase_enabled && !m.is_you && m.active && (
                            <button className="mt-1 text-xs text-brand-300 hover:underline" onClick={() => setProvision(m)}>Enable Firebase sign-in</button>
                          )}
                          {m.firebase_enabled && <div className="mt-1 text-xs text-subtle">Firebase sign-in enabled</div>}
                        </div>
                      </div>
                    </td>
                    <td className="px-3 py-3">
                      {m.is_you ? <span className="text-[13px] text-fg2">{ROLE_LABEL[m.role]}</span> : (
                        <select className="rounded-md border-0 bg-white/[0.04] px-2 py-1 text-xs text-fg ring-1 ring-inset ring-white/10" value={m.role}
                          onChange={(e) => update(m, { role: e.target.value })}>
                          {ROLES.map((r) => <option key={r.key} value={r.key}>{ROLE_LABEL[r.key]}</option>)}
                        </select>
                      )}
                    </td>
                    <td className="px-3 py-3">
                      {m.is_you ? <Badge tone="emerald">active</Badge> : (
                        <button onClick={() => update(m, { active: !m.active })}>
                          <Badge tone={m.active ? "emerald" : "slate"}>{m.active ? "active" : "removed"}</Badge>
                        </button>
                      )}
                    </td>
                    <td className="px-5 py-3 text-right font-mono text-[11px] text-subtle">{ago(m.created_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table></div>
          )}
        </Card>
        <Card kicker="Separation of duties" title="Roles">
          <ul className="space-y-3.5">
            {ROLES.map((r) => (
              <li key={r.key}>
                <div className="text-[13px] font-medium text-fg">{ROLE_LABEL[r.key]}</div>
                <div className="text-xs leading-relaxed text-muted">{r.does}</div>
              </li>
            ))}
          </ul>
          <div className="mt-4 rounded-lg border border-line bg-white/[0.02] px-3 py-2.5 text-xs leading-relaxed text-muted">
            Nobody can approve a record they uploaded, change their own role, or remove their own access.
          </div>
        </Card>
      </div>
      <AddMember open={open} onClose={() => setOpen(false)} onDone={load} />
      <EnableFirebase member={provision} onClose={() => setProvision(null)} onDone={load} />
    </>
  );
}

function EnableFirebase({ member, onClose, onDone }: { member: Member | null; onClose: () => void; onDone: () => void }) {
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  useEffect(() => { setPassword(""); setError(""); }, [member?.id]);
  const submit = async () => {
    if (!member) return;
    setBusy(true); setError("");
    try {
      const result = await api.post<{ temporary_password: string }>(`/api/users/${member.id}/firebase`);
      setPassword(result.temporary_password);
      onDone();
    } catch (e) { setError(e instanceof Error ? e.message : "Could not enable Firebase sign-in"); }
    finally { setBusy(false); }
  };
  return <Modal open={!!member} onClose={() => { if (!busy) onClose(); }} title="Enable Firebase sign-in" footer={password ?
    <Button variant="primary" onClick={onClose}>Done</Button> : <>
      <Button variant="ghost" disabled={busy} onClick={onClose}>Cancel</Button>
      <Button variant="primary" loading={busy} onClick={submit}>Enable sign-in</Button>
    </>}>
    {password ? <div className="space-y-3"><Alert tone="emerald">Firebase sign-in is enabled. Share this temporary password privately; it will not be shown again.</Alert>
      <div className="flex items-center gap-2 rounded-lg border border-line bg-white/[0.03] px-3 py-2 font-mono text-sm text-fg">
        <span className="flex-1">{password}</span><button onClick={() => navigator.clipboard?.writeText(password)} title="Copy"><Copy className="h-4 w-4" /></button>
      </div><p className="text-xs text-muted">The member can reset their password from the sign-in page.</p></div> : <div className="space-y-3">
      <p className="text-sm text-fg2">Create a Firebase account for {member?.email}. Their previous local password and local sessions will stop working; you will receive a new temporary password.</p>
      {error && <Alert>{error}</Alert>}
    </div>}
  </Modal>;
}

function AddMember({ open, onClose, onDone }: { open: boolean; onClose: () => void; onDone: () => void }) {
  const { me } = useAuth();
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [role, setRole] = useState("reviewer");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const [created, setCreated] = useState<{ email: string; temp: string | null } | null>(null);
  const reset = () => { setName(""); setEmail(""); setPassword(""); setErr(""); setCreated(null); };
  const submit = async () => {
    setBusy(true);
    setErr("");
    try {
      const r = await api.post<{ temporary_password: string | null }>("/api/users", { name, email, role, password: password || null });
      setCreated({ email, temp: r.temporary_password });
      onDone();
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Could not add member");
    } finally {
      setBusy(false);
    }
  };
  return (
    <Modal open={open} onClose={() => { reset(); onClose(); }} title="Add a member" footer={created ? (
      <Button variant="primary" onClick={() => { reset(); onClose(); }}>Done</Button>
    ) : (<>
      <Button variant="ghost" onClick={() => { reset(); onClose(); }}>Cancel</Button>
      <Button variant="primary" loading={busy} disabled={name.length < 2 || !email} onClick={submit}>Add member</Button>
    </>)}>
      {created ? (
        <div className="space-y-3">
          <Alert tone="emerald"><b>{created.email}</b> can now sign in.</Alert>
          {created.temp && (
            <div>
              <div className="mb-1.5 text-xs text-fg2">Temporary password: share it privately. {me?.auth_provider === "firebase" ? "They can reset it from the sign-in page." : "They can change it from their account menu."}</div>
              <div className="flex items-center gap-2 rounded-lg border border-line bg-white/[0.03] px-3 py-2 font-mono text-sm text-fg">
                <span className="flex-1">{created.temp}</span>
                <button onClick={() => navigator.clipboard?.writeText(created.temp ?? "")} className="rounded p-1 text-subtle hover:bg-white/[0.06] hover:text-fg" title="Copy"><Copy className="h-4 w-4" /></button>
              </div>
            </div>
          )}
        </div>
      ) : (
        <div className="space-y-3">
          <Field label="Full name"><input className={inputCls} value={name} onChange={(e) => setName(e.target.value)} /></Field>
          <Field label="Work email"><input className={inputCls} type="email" value={email} onChange={(e) => setEmail(e.target.value)} /></Field>
          <Field label="Role">
            <select className={inputCls} value={role} onChange={(e) => setRole(e.target.value)}>
              {ROLES.map((r) => <option key={r.key} value={r.key}>{ROLE_LABEL[r.key]}</option>)}
            </select>
          </Field>
          <Field label="Password (optional)" hint="Leave empty to generate a strong temporary password">
            <input className={inputCls} type="password" value={password} onChange={(e) => setPassword(e.target.value)} autoComplete="new-password" />
          </Field>
          {err && <Alert>{err}</Alert>}
        </div>
      )}
    </Modal>
  );
}
