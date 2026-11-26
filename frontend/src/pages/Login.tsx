import clsx from "clsx";
import { Building2, Eye, EyeOff, Lock } from "../components/icons";
import { useEffect, useState } from "react";
import { Navigate, useNavigate } from "react-router-dom";
import { Logo } from "../components/Layout";
import GlobalWaveBackground from "../landing/GlobalWaveBackground";
import { Alert, Button, Field, Segmented, inputCls } from "../components/ui";
import { api } from "../lib/api";
import { useAuth } from "../lib/auth";
import { firebaseConfigured } from "../lib/firebase-config";
import { ThemeToggle } from "../lib/theme";

export default function Login() {
  const { me, login, loading, refresh } = useAuth();
  const nav = useNavigate();
  const [mode, setMode] = useState<"signin" | "signup">("signin");
  const [signupOn, setSignupOn] = useState(true);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [org, setOrg] = useState("");
  const [name, setName] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    api.get<{ signup: boolean }>("/api/auth/config").then((c) => setSignupOn(c.signup)).catch(() => undefined);
  }, []);
  if (!loading && me) return <Navigate to="/" replace />;

  const strength = password.length === 0 ? 0 : Math.min(4, (password.length >= 10 ? 1 : 0) + (/[a-z]/i.test(password) && /\d/.test(password) ? 1 : 0)
    + (/[^A-Za-z0-9]/.test(password) ? 1 : 0) + (password.length >= 14 ? 1 : 0));

  const submit = async (e?: React.FormEvent) => {
    e?.preventDefault();
    setBusy(true);
    setError("");
    try {
      if (mode === "signin") await login(email, password);
      else {
        if (firebaseConfigured) await (await import("../lib/firebase")).firebaseSignIn(email, password, { organisation: org, name });
        else await api.post("/api/auth/signup", { organisation: org, name, email, password });
        await refresh();
      }
      nav("/");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Something went wrong");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="relative flex min-h-screen items-center justify-center overflow-hidden px-4 py-10 sm:px-6">
      <GlobalWaveBackground />
      <div className="absolute right-5 top-5 z-10"><ThemeToggle /></div>
      <div className="relative w-full max-w-[450px] rounded-3xl border border-line bg-surface/90 p-6 shadow-card backdrop-blur-sm sm:p-10">
          <div className="mb-8"><Logo /></div>
          {signupOn && (
            <div className="mb-6">
              <Segmented value={mode} onChange={(m) => { setMode(m); setError(""); }}
                options={[{ key: "signin", label: "Sign in" }, { key: "signup", label: "Create workspace" }]} />
            </div>
          )}
          <h2 className="text-[22px] font-semibold tracking-tight text-fg">{mode === "signin" ? "Welcome back" : "Create your hospital workspace"}</h2>
          <p className="mt-1 text-[13.5px] text-muted">
            {mode === "signin" ? "Sign in with your work account." : "It starts empty and private to you. Invite your team whenever you are ready."}
          </p>

          <form onSubmit={submit} className="mt-6 space-y-4">
            {mode === "signup" && (
              <>
                <Field label="Hospital or organisation">
                  <div className="relative">
                    <Building2 className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-subtle" />
                    <input className={clsx(inputCls, "pl-9")} value={org} onChange={(e) => setOrg(e.target.value)} placeholder="e.g. Asha Clinic, Varanasi" required minLength={2} />
                  </div>
                </Field>
                <Field label="Your name"><input className={inputCls} value={name} onChange={(e) => setName(e.target.value)} required minLength={2} autoComplete="name" /></Field>
              </>
            )}
            <Field label="Work email">
              <input className={inputCls} type="email" autoComplete="username" value={email} onChange={(e) => setEmail(e.target.value)} required />
            </Field>
            <div>
              <label htmlFor="login-password" className="mb-1.5 block text-xs font-medium text-fg2">Password</label>
              <div className="relative">
                <input id="login-password" className={clsx(inputCls, "pr-11")} type={showPassword ? "text" : "password"} autoComplete={mode === "signin" ? "current-password" : "new-password"} aria-describedby={mode === "signup" ? "login-password-hint" : undefined} value={password} onChange={(e) => setPassword(e.target.value)} required />
                <button type="button" aria-label={showPassword ? "Hide password" : "Show password"} aria-pressed={showPassword} onClick={() => setShowPassword((shown) => !shown)} className="absolute right-2 top-1/2 -translate-y-1/2 rounded p-1.5 text-muted hover:text-fg">{showPassword ? <EyeOff size={17} /> : <Eye size={17} />}</button>
              </div>
              {mode === "signup" && password && (
                <div className="mt-2 flex gap-1">
                  {[0, 1, 2, 3].map((k) => (
                    <div key={k} className={clsx("h-1 flex-1 rounded-full transition", k < strength ? ["bg-rose-400", "bg-amber-400", "bg-brand-400", "bg-emerald-400"][strength - 1] : "bg-white/[0.06]")} />
                  ))}
                </div>
              )}
              {mode === "signup" && <span id="login-password-hint" className="mt-1.5 block text-xs text-subtle">At least 10 characters, with letters and numbers</span>}
            </div>
            {error && <Alert>{error}</Alert>}
            <Button variant="primary" size="lg" className="w-full" loading={busy} type="submit">
              {mode === "signin" ? "Sign in" : "Create workspace"}
            </Button>
            <p className="flex items-center justify-center gap-1.5 text-[11.5px] text-subtle">
              <Lock className="h-3 w-3" /> {firebaseConfigured ? "Firebase sign-in · HttpOnly session" : "Session in an HttpOnly cookie · securely hashed passwords"}
            </p>
            {firebaseConfigured && mode === "signin" && <button type="button" className="text-sm text-brand-300" onClick={async () => {
              try { await (await import("../lib/firebase")).resetFirebasePassword(email); setError("If the account exists, a reset email may be sent."); }
              catch { setError("Could not send a reset email. Check your email and connection."); }
            }}>Forgot password?</button>}
          </form>

      </div>
    </div>
  );
}
