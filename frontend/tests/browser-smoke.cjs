// Run with MEDSHIELD_PLAYWRIGHT_NODE pointing to an installed Playwright package.
// Starts a disposable local server and database; never targets a configured deployment.
const { chromium } = require(process.env.MEDSHIELD_PLAYWRIGHT_NODE || "playwright");
const { spawn } = require("node:child_process");
const fs = require("node:fs");
const path = require("node:path");
const assert = require("node:assert/strict");
const root = path.resolve(__dirname, "../..");
const temp = fs.mkdtempSync(path.join(root, "tmp-medshield-smoke-"));
const frontend = path.resolve(process.env.MEDSHIELD_E2E_FRONTEND || path.join(root, "frontend/dist"));
const runner = "import os; from pathlib import Path; import uvicorn; import medshield.api.app as m; m.FRONTEND = Path(os.environ['MEDSHIELD_E2E_FRONTEND']); uvicorn.run(m.create_app(), host='127.0.0.1', port=int(os.environ['MEDSHIELD_E2E_PORT']))";

(async () => {
  const port = await new Promise((resolve, reject) => {
    const listener = require("node:net").createServer();
    listener.once("error", reject);
    listener.listen(0, "127.0.0.1", () => { const port = listener.address().port; listener.close(() => resolve(port)); });
  });
  const base = `http://127.0.0.1:${port}`;
  const server = spawn(process.env.MEDSHIELD_PYTHON || path.join(root, ".venv-trocr/Scripts/python.exe"), ["-c", runner], {
  cwd: path.join(root, "backend"), windowsHide: true, stdio: "ignore", env: { ...process.env,
    MEDSHIELD_DATA_DIR: temp, MEDSHIELD_DATABASE_PROFILE: "local_offline", MEDSHIELD_DATABASE_URL: `sqlite:///${path.join(temp, "test.db").replaceAll("\\", "/")}`,
    MEDSHIELD_SANDBOX: "0", MEDSHIELD_SEED_DEMO: "0", MEDSHIELD_ALLOW_SIGNUP: "1", FIREBASE_PROJECT_ID: "",
    MEDSHIELD_ALLOWED_ORIGINS: base, MEDSHIELD_E2E_FRONTEND: frontend, MEDSHIELD_E2E_PORT: String(port),
  },
  });
  let browser;
  try {
    let ready = false;
    for (let i = 0; i < 120; i++) {
      if (server.exitCode !== null) throw new Error("Test server exited during startup");
      try { if ((await fetch(`${base}/api/health`)).ok) { ready = true; break; } } catch {}
      await new Promise((resolve) => setTimeout(resolve, 250));
    }
    if (!ready) throw new Error("Test server startup timed out");
    browser = await chromium.launch({ executablePath: process.env.MEDSHIELD_CHROMIUM, headless: true });
    for (const viewport of [{ width: 1440, height: 900 }, { width: 390, height: 844 }]) {
      const context = await browser.newContext({ viewport });
      const page = await context.newPage();
      const errors = [];
      page.on("pageerror", (error) => errors.push(error.message));
      const signup = await context.request.post(`${base}/api/auth/signup`, { data: {
        organisation: "Smoke Clinic", name: "Test User", email: `smoke${viewport.width}@example.test`, password: "Browser-secure-2026",
      } });
      assert.equal(signup.status(), 201, "signup");
      if (viewport.width > 1024) {
        await page.route("**/api/workspace", async (route) => { await new Promise((resolve) => setTimeout(resolve, 3000)); await route.continue(); });
        await page.goto(base + "/", { waitUntil: "domcontentloaded" });
        await page.getByRole("heading", { name: /protect your first record/i }).waitFor({ timeout: 2000 });
        assert.equal(await page.getByRole("button", { name: /explore with sample records/i }).isDisabled(), true);
        await page.getByRole("button", { name: /explore with sample records/i }).waitFor({ state: "visible" });
        await page.waitForFunction(() => ![...document.querySelectorAll("button")].find((el) => el.textContent?.includes("Explore with sample records"))?.disabled, null, { timeout: 10000 });
        await page.unroute("**/api/workspace");
        await page.route("**/api/workspace", async (route) => { await new Promise((resolve) => setTimeout(resolve, 3000)); await route.continue(); });
        await page.route("**/api/documents/overview", (route) => route.fulfill({ status: 503, contentType: "application/json", body: JSON.stringify({ detail: "Overview unavailable" }) }));
        await page.goto(base + "/", { waitUntil: "domcontentloaded" });
        await page.getByText("Overview unavailable").waitFor({ timeout: 2000 });
        await page.unroute("**/api/documents/overview");
        await page.getByRole("button", { name: "Try again" }).click();
        await page.getByRole("heading", { name: /protect your first record/i }).waitFor({ timeout: 2000 });
        await page.waitForFunction(() => ![...document.querySelectorAll("button")].find((el) => el.textContent?.includes("Explore with sample records"))?.disabled, null, { timeout: 10000 });
        await page.unroute("**/api/workspace");
        let fallbackRequests = 0;
        const countFallback = (request) => { if (request.url().endsWith("/api/documents")) fallbackRequests++; };
        page.on("request", countFallback);
        await page.route("**/api/documents/overview", (route) => route.fulfill({ status: 404 }));
        await page.goto(base + "/", { waitUntil: "domcontentloaded" });
        await page.getByRole("heading", { name: /protect your first record/i }).waitFor({ timeout: 10000 });
        assert.equal(fallbackRequests, 1, "older backends use the existing list endpoint");
        page.off("request", countFallback);
        await page.unroute("**/api/documents/overview");
      }
      for (const [route, heading] of [["/", /protect your first record/i], ["/documents", /records/i], ["/review", /review queue/i], ["/security", /security/i], ["/team", /team/i], ["/settings", /settings/i], ["/playground", /select a document/i], ["/playground/text", /paste any record/i]]) {
        await page.goto(base + route);
        await page.getByRole("heading", { name: heading }).first().waitFor({ timeout: 15000 });
        assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true, `${route} overflow at ${viewport.width}`);
      }
      await page.goto(base + "/review");
      await page.getByText("Nothing is waiting for your review.").waitFor({ timeout: 15000 });
      await page.route("**/api/reviews/page?**", (route) => route.fulfill({ status: 503, contentType: "application/json", body: JSON.stringify({ detail: "Queue unavailable" }) }));
      await page.reload();
      await page.getByText("Queue unavailable").waitFor({ timeout: 15000 });
      await page.unroute("**/api/reviews/page?**");
      await page.getByRole("button", { name: "Try again" }).click();
      await page.getByText("Nothing is waiting for your review.").waitFor({ timeout: 15000 });
      if (viewport.width > 1024) {
        await page.goto(base + "/documents");
        let documentRequests = 0;
        page.on("request", (request) => { if (request.isNavigationRequest() && request.resourceType() === "document") documentRequests++; });
        await page.locator('aside[aria-label="Workspace navigation"]').getByRole("link", { name: "Review Queue" }).click();
        await page.getByRole("heading", { name: "Review queue" }).waitFor();
        assert.equal(documentRequests, 0, "internal navigation should not reload the document");

        // Use only the repository's synthetic fixture in this disposable workspace.
        await page.goto(base + "/documents");
        await page.locator('input[aria-label="Medical records"]').setInputFiles(path.join(root, "samples/discharge_summary.txt"));
        await page.getByRole("button", { name: "Protect 1 file" }).click();
        await page.waitForURL(/\/playground\?document=[a-f0-9]+$/, { timeout: 30000 });
        const documentId = new URL(page.url()).searchParams.get("document");
        await page.goto(base + "/review");
        await page.locator(`a[href="/review/${documentId}"]`).waitFor({ timeout: 30000 });
        const queuePattern = "**/api/reviews/page?**";
        await page.route(queuePattern, (route) => route.fulfill({ status: 503, contentType: "application/json", body: JSON.stringify({ detail: "Refresh unavailable" }) }));
        await page.evaluate(() => document.dispatchEvent(new Event("visibilitychange")));
        await page.getByText("Showing the last loaded queue.", { exact: false }).waitFor();
        assert.equal(await page.locator(`a[href="/review/${documentId}"]`).count(), 1);
        await page.unroute(queuePattern);
        await page.route(queuePattern, (route) => route.fulfill({ status: 403, contentType: "application/json", body: JSON.stringify({ detail: "Access denied" }) }));
        await page.getByRole("button", { name: "Try again" }).click();
        await page.getByText("Access denied").waitFor();
        assert.equal(await page.locator(`a[href="/review/${documentId}"]`).count(), 0);
        await page.unroute(queuePattern);
        await page.getByRole("button", { name: "Try again" }).click();
        await page.locator(`a[href="/review/${documentId}"]`).waitFor();
        const other = await browser.newContext();
        const otherSignup = await other.request.post(`${base}/api/auth/signup`, { data: {
          organisation: "Other Clinic", name: "Other User", email: "other@example.test", password: "Browser-secure-2026",
        } });
        assert.equal(otherSignup.status(), 201);
        assert.equal((await other.request.get(`${base}/api/documents/${documentId}`)).status(), 404);
        assert.equal((await (await other.request.get(`${base}/api/reviews/count`)).json()).count, 0);
        await other.close();
        await page.locator(`a[href="/review/${documentId}"]`).click();
        await page.getByRole("button", { name: "Confirm all" }).click({ timeout: 30000 });
        await page.getByRole("button", { name: "Submit and re-run protection" }).click();
        await page.waitForURL(`${base}/documents/${documentId}`, { timeout: 30000 });
        await page.getByRole("button", { name: "Approve and release" }).waitFor({ timeout: 30000 });
        await page.getByRole("button", { name: "Approve and release" }).click();
        await page.getByRole("dialog").getByRole("button", { name: /Approve v\d+/ }).click();
        await page.getByRole("button", { name: "Download protected file" }).click();
        const dialog = page.getByRole("dialog");
        await dialog.getByRole("button", { name: "Internal team", exact: true }).click();
        const downloadPromise = page.waitForEvent("download");
        await dialog.getByRole("button", { name: "Download", exact: true }).click();
        const download = await downloadPromise;
        const protectedText = fs.readFileSync(await download.path(), "utf8");
        assert.equal(protectedText.includes("Sharma"), false);
        assert.equal(protectedText.includes("Parkinson"), true);
      }
      assert.deepEqual(errors, []);
      await context.close();
      console.log(`PASS route smoke and empty review queue (${viewport.width}px)`);
    }
  } finally {
    if (browser) await browser.close();
    server.kill();
    await new Promise((resolve) => server.once("exit", resolve));
    try { fs.rmSync(temp, { recursive: true, force: true, maxRetries: 5, retryDelay: 500 }); }
    catch { console.error(`Could not remove isolated test data at ${temp}`); }
  }
})().catch((error) => { console.error(error); process.exitCode = 1; });
