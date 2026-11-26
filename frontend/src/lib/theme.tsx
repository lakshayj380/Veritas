import { createContext, useContext, useEffect, useState, type ReactNode } from "react";
import { Monitor, Moon, Sun } from "../components/icons";
import { Tooltip } from "../components/Tooltip";

export type Appearance = "light" | "dark" | "system";
const KEY = "medshield-appearance";
const ThemeContext = createContext<{ appearance: Appearance; resolved: "light" | "dark"; setAppearance: (value: Appearance) => void } | null>(null);

function readAppearance(): Appearance {
  try {
    const value = localStorage.getItem(KEY);
    return value === "light" || value === "dark" ? value : "system";
  } catch { return "system"; }
}

export function ThemeProvider({ children }: { children: ReactNode }) {
  const [appearance, setAppearance] = useState<Appearance>(readAppearance);
  const [systemDark, setSystemDark] = useState(() => window.matchMedia("(prefers-color-scheme: dark)").matches);
  const resolved = appearance === "system" ? (systemDark ? "dark" : "light") : appearance;
  useEffect(() => {
    const media = window.matchMedia("(prefers-color-scheme: dark)");
    const onChange = () => setSystemDark(media.matches);
    media.addEventListener("change", onChange);
    return () => media.removeEventListener("change", onChange);
  }, []);
  useEffect(() => {
    document.documentElement.dataset.theme = resolved;
    try { localStorage.setItem(KEY, appearance); } catch { /* Preference remains active for this session. */ }
  }, [appearance, resolved]);
  return <ThemeContext.Provider value={{ appearance, resolved, setAppearance }}>{children}</ThemeContext.Provider>;
}

export function useTheme() {
  const context = useContext(ThemeContext);
  if (!context) throw new Error("ThemeProvider missing");
  return context;
}

export function ThemeToggle() {
  const { resolved, setAppearance } = useTheme();
  const label = `Switch to ${resolved === "dark" ? "light" : "dark"} mode`;
  return <Tooltip label={label} align="end" hoverOnly><button type="button" className="theme-toggle" aria-label={label}
    onClick={() => setAppearance(resolved === "dark" ? "light" : "dark")}>
    {resolved === "dark" ? <Sun size={18} /> : <Moon size={18} />}
  </button></Tooltip>;
}

export function AppearanceSettings() {
  const { appearance, setAppearance } = useTheme();
  const choices = [{ value: "light", label: "Light", Icon: Sun }, { value: "dark", label: "Dark", Icon: Moon }, { value: "system", label: "System", Icon: Monitor }] as const;
  return <div className="appearance-options" role="group" aria-label="Appearance">
    {choices.map(({ value, label, Icon }) => <button key={value} type="button" aria-pressed={appearance === value} onClick={() => setAppearance(value)} className="appearance-choice"><Icon size={17} />{label}</button>)}
  </div>;
}
