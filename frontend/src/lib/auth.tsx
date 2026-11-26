import { createContext, useCallback, useContext, useEffect, useRef, useState, type ReactNode } from "react";
import { api, ApiError, clearPendingGets } from "./api";
import type { Me } from "./types";
import { firebaseConfigured } from "./firebase-config";

interface AuthState {
  me: Me | null;
  permissions: string[];
  loading: boolean;
  error: string;
  login: (email: string, password: string) => Promise<void>;
  logout: () => Promise<void>;
  refresh: () => Promise<void>;
  can: (perm: string) => boolean;
}

const Ctx = createContext<AuthState | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [me, setMe] = useState<Me | null>(null);
  const [permissions, setPermissions] = useState<string[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const sessionGeneration = useRef(0);

  const refresh = useCallback(async () => {
    const generation = ++sessionGeneration.current;
    try {
      const r = await api.get<{ user: Me; permissions: string[] }>("/api/auth/me");
      if (generation !== sessionGeneration.current) return;
      setMe(r.user);
      setPermissions(r.permissions);
      setError("");
    } catch (error) {
      if (generation !== sessionGeneration.current) return;
      setMe(null);
      setPermissions([]);
      setError(error instanceof ApiError && error.status === 401 ? "" : "Unable to check your session. Check the server connection and retry.");
      throw error;
    } finally {
      if (generation === sessionGeneration.current) setLoading(false);
    }
  }, []);

  useEffect(() => {
    void refresh().catch(() => undefined);
  }, [refresh]);

  useEffect(() => {
    const expired = () => { sessionGeneration.current++; clearPendingGets(); setMe(null); setPermissions([]); setError(""); setLoading(false); };
    window.addEventListener("medshield:session-expired", expired);
    return () => window.removeEventListener("medshield:session-expired", expired);
  }, []);

  const login = async (email: string, password: string) => {
    sessionGeneration.current++;
    clearPendingGets();
    setLoading(false);
    if (firebaseConfigured) {
      try {
        await (await import("./firebase")).firebaseSignIn(email, password);
      } catch (err) {
        try {
          await api.post("/api/auth/login", { email, password });
        } catch {
          throw err;
        }
      }
    } else {
      await api.post("/api/auth/login", { email, password });
    }
    await refresh();
  };

  const logout = async () => {
    await api.post("/api/auth/logout");
    sessionGeneration.current++;
    clearPendingGets();
    setMe(null);
    setPermissions([]);
  };

  const can = useCallback((p: string) => permissions.includes(p), [permissions]);

  return (
    <Ctx.Provider value={{ me, permissions, loading, error, login, logout, refresh, can }}>
      {children}
    </Ctx.Provider>
  );
}

export function useAuth() {
  const c = useContext(Ctx);
  if (!c) throw new Error("AuthProvider missing");
  return c;
}
