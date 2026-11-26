// Code only: no document or permission data is prefetched.
export const routeModules = {
  overview: () => import("../pages/Overview"),
  analysis: () => import("../pages/LiveAnalysis"),
  documents: () => import("../pages/Documents"),
  review: () => import("../pages/Review"),
  security: () => import("../pages/Security"),
  team: () => import("../pages/Team"),
  settings: () => import("../pages/Settings"),
};

const navigationModules: Record<string, () => Promise<unknown>> = {
  "/": routeModules.overview,
  "/playground": routeModules.analysis,
  "/documents": routeModules.documents,
  "/review": routeModules.review,
  "/security": routeModules.security,
  "/team": routeModules.team,
  "/settings": routeModules.settings,
};

export function prefetchRoute(path: string) {
  const connection = (navigator as Navigator & { connection?: { saveData?: boolean; effectiveType?: string } }).connection;
  if (connection?.saveData || /(^|-)2g$/.test(connection?.effectiveType ?? "")) return;
  void navigationModules[path]?.().catch(() => { /* Navigation's error boundary handles a later failure. */ });
}
