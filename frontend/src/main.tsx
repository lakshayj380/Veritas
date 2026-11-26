import React from "react";
import ReactDOM from "react-dom/client";
import { ReactLenis, useLenis } from "lenis/react";
import { BrowserRouter, Navigate, Route, Routes, useLocation } from "react-router-dom";
import { Layout } from "./components/Layout";
import { Alert, Button, Spinner } from "./components/ui";
import "lenis/dist/lenis.css";
import "./index.css";
import { AuthProvider, useAuth } from "./lib/auth";
import { ThemeProvider } from "./lib/theme";
import { routeModules } from "./lib/routes";
const DocumentDetail = React.lazy(() => import("./pages/DocumentDetail"));
const Documents = React.lazy(routeModules.documents);
const Login = React.lazy(() => import("./pages/Login"));
const LiveAnalysis = React.lazy(routeModules.analysis);
const Overview = React.lazy(routeModules.overview);
const Playground = React.lazy(() => import("./pages/Playground"));
const ReviewQueue = React.lazy(() => routeModules.review().then((m) => ({ default: m.ReviewQueue })));
const ReviewWorkspace = React.lazy(() => routeModules.review().then((m) => ({ default: m.ReviewWorkspace })));
const Security = React.lazy(routeModules.security);
const Settings = React.lazy(routeModules.settings);
const Team = React.lazy(routeModules.team);

class PageErrorBoundary extends React.Component<{ children: React.ReactNode }, { failed: boolean }> {
  state = { failed: false };
  static getDerivedStateFromError() { return { failed: true }; }
  render() {
    if (this.state.failed) return <Alert>Could not display this page. <Button onClick={() => window.location.reload()}>Reload application</Button></Alert>;
    return this.props.children;
  }
}

function Page({ children }: { children: React.ReactNode }) {
  const { pathname } = useLocation();
  return <PageErrorBoundary key={pathname}><React.Suspense fallback={<Spinner label="Loading page" />}>{children}</React.Suspense></PageErrorBoundary>;
}

function page(element: React.ReactNode) {
  return <Page>{element}</Page>;
}

function Protected() {
  const { me, loading, error, refresh } = useAuth();
  if (loading) return <Spinner label="Checking session" />;
  if (error) return <Alert>{error} <Button onClick={() => void refresh().catch(() => undefined)}>Try again</Button></Alert>;
  if (!me) return <Navigate to="/login" replace />;
  return <Layout />;
}

function StopScrollOnNavigation() {
  const lenis = useLenis();
  const { pathname } = useLocation();
  React.useEffect(() => {
    // Stop leftover momentum without overriding browser history restoration.
    lenis?.scrollTo(window.scrollY, { immediate: true });
  }, [lenis, pathname]);
  return null;
}

ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <ThemeProvider><ReactLenis root options={{ autoRaf: true, allowNestedScroll: true, anchors: true, stopInertiaOnNavigate: true, naiveDimensions: true }}><BrowserRouter>
      <StopScrollOnNavigation />
      <AuthProvider>
        <Routes>
          <Route path="/login" element={page(<Login />)} />
          <Route element={<Protected />}>
            <Route index element={page(<Overview />)} />
            <Route path="playground" element={page(<LiveAnalysis />)} />
            <Route path="playground/text" element={page(<Playground />)} />
            <Route path="documents" element={page(<Documents />)} />
            <Route path="documents/:id" element={page(<DocumentDetail />)} />
            <Route path="review" element={page(<ReviewQueue />)} />
            <Route path="review/:id" element={page(<ReviewWorkspace />)} />
            <Route path="security" element={page(<Security />)} />
            <Route path="team" element={page(<Team />)} />
            <Route path="settings" element={page(<Settings />)} />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Route>
        </Routes>
      </AuthProvider>
    </BrowserRouter></ReactLenis></ThemeProvider>
  </React.StrictMode>,
);
