// Keep the landing page and workspace styles isolated by loading only the
// entry point needed for the initial page. The workspace retains its routes.
async function start() {
  if (window.location.pathname === "/") {
    try {
      const session = await fetch("/api/auth/me", { credentials: "same-origin" });
      if (session.ok) {
        await import("./main");
        return;
      }
    } catch {
      // The landing page is still useful when the API cannot be reached.
    }
    await import("./landing/main");
    return;
  }
  await import("./main");
}

void start();
