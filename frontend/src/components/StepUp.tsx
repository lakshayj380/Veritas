import { KeyRound } from "./icons";
import { useCallback, useState } from "react";
import { api } from "../lib/api";
import { useAuth } from "../lib/auth";
import { Alert, Button, Field, Modal, inputCls } from "./ui";

/** Re-authentication for high-risk actions. Resolves once the session is stepped up. */
export function useStepUp() {
  const { me, refresh } = useAuth();
  const [pending, setPending] = useState<null | (() => Promise<void> | void)>(null);
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const run = useCallback((action: () => Promise<void> | void, needed = true) => {
    if (!needed) return action();
    if (me?.stepped_up && me.stepup_until * 1000 > Date.now() + 5000) return action();
    setPassword("");
    setError("");
    setPending(() => action);
  }, [me?.stepped_up, me?.stepup_until]);

  const close = () => { if (!busy) { setPending(null); setPassword(""); setError(""); } };

  const submit = async () => {
    if (busy) return;
    setBusy(true);
    setError("");
    try {
      if (me?.auth_provider === "firebase" && me.email) await (await import("../lib/firebase")).firebaseStepUp(me.email, password);
      else await api.post("/api/auth/step-up", { password });
      await refresh();
      const a = pending;
      setPending(null);
      setPassword("");
      await a?.();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Re-authentication failed");
    } finally {
      setBusy(false);
    }
  };

  const modal = (
    <Modal
      open={pending !== null}
      onClose={close}
      title={<span className="flex items-center gap-2"><KeyRound className="h-4 w-4 text-brand-300" /> Confirm it's you</span>}
      footer={<>
        <Button variant="ghost" disabled={busy} onClick={close}>Cancel</Button>
        <Button variant="primary" loading={busy} onClick={submit} disabled={!password}>Verify and continue</Button>
      </>}
    >
      <p className="mb-3 text-sm text-fg2">
        Your workspace requires password confirmation for this action. Enter your password to continue. The confirmation is recorded in the audit trail.
      </p>
      <Field label="Password">
        <input autoFocus autoComplete="current-password" type="password" className={inputCls} value={password} onChange={(e) => setPassword(e.target.value)}
          onKeyDown={(e) => e.key === "Enter" && password && submit()} />
      </Field>
      {error && <div className="mt-3"><Alert>{error}</Alert></div>}
    </Modal>
  );
  return { run, modal };
}
