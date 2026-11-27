"""Real-browser regression checks. Run after `npm run build`.

Install backend[browser,dev,ner], then `python -m playwright install chromium`.
The test owns an isolated temporary database/server; it never uses live data.
MEDSHIELD_CHROMIUM optionally selects an existing Chromium executable.
MEDSHIELD_PYTHON optionally selects the Python with the backend installed.
MEDSHIELD_E2E_OUTPUT optionally retains screenshots outside the repository.
MEDSHIELD_E2E_FRONTEND optionally selects a separately built frontend directory.
"""
from __future__ import annotations

import os
from pathlib import Path
import re
import math
import statistics
import socket
import subprocess
import sys
import tempfile
import time
from urllib.request import urlopen
from urllib.parse import parse_qs, urlparse

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[2]
PASSWORD = "Browser-secure-2026"


def assert_fits(page):
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), "Page overflows the viewport"


def signup(page, base, label):
    page.goto(base + "/login")
    expect(page.get_by_label("Password", exact=True)).to_have_count(1)
    page.get_by_role("button", name="Create workspace", exact=True).click()
    page.get_by_label("Hospital or organisation").fill(f"Browser {label} Clinic")
    page.get_by_label("Your name").fill("Kavya Iyer")
    page.get_by_label("Work email").fill(f"{label}@browser.example")
    password_field = page.get_by_label("Password", exact=True)
    expect(password_field).to_have_count(1)
    expect(password_field).to_have_attribute("aria-describedby", "login-password-hint")
    password_field.fill(PASSWORD)
    page.get_by_role("button", name="Show password", exact=True).click()
    expect(password_field).to_have_attribute("type", "text")
    page.get_by_role("button", name="Hide password", exact=True).click()
    expect(password_field).to_have_attribute("type", "password")
    page.locator("form button[type=submit]").click()
    page.wait_for_url(base + "/")
    expect(page.get_by_role("heading", name="Let's protect your first record, Kavya.")).to_be_visible()
    assert page.request.get(base + "/api/documents").json() == []
    assert_fits(page)


def sign_in(page, base, label):
    page.goto(base + "/login")
    page.get_by_label("Work email").fill(f"{label}@browser.example")
    page.get_by_label("Password", exact=True).fill(PASSWORD)
    page.locator("form button[type=submit]").click()
    page.wait_for_url(base + "/")
    expect(page.get_by_role("heading", name="Let's protect your first record, Kavya.")).to_be_visible()


def full_flow(browser, base, output, label, viewport):
    context = browser.new_context(viewport=viewport, accept_downloads=True)
    context.route("https://identitytoolkit.googleapis.com/**", lambda route: route.abort())
    context.route("https://securetoken.googleapis.com/**", lambda route: route.abort())
    page = context.new_page()
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    signup(page, base, label)
    benchmark_requests = []
    page.on("request", lambda request: benchmark_requests.append(request.url) if "/api/benchmark" in request.url else None)
    sidebar = page.locator('aside[aria-label="Workspace navigation"]')
    if viewport["width"] < 1024:
        page.get_by_role("button", name="Open navigation").click()
    expect(sidebar.get_by_role("link", name="Benchmark")).to_have_count(0)
    for nav_label in ("Overview", "Live Analysis", "Documents", "Review Queue", "Security Centre", "Team"):
        expect(sidebar.get_by_role("link", name=nav_label, exact=True)).to_have_count(1)
    if viewport["width"] < 1024:
        sidebar.get_by_role("button", name="Close navigation").click()
    page.goto(base + "/benchmark")
    page.wait_for_url(base + "/")
    expect(page.get_by_role("heading", name="Let's protect your first record, Kavya.")).to_be_visible()
    assert not benchmark_requests, "Removed route must not request benchmark data"
    page.goto(base + "/team")
    expect(page.get_by_role("heading", name="Team", exact=True)).to_be_visible()
    expect(page.get_by_role("row", name=re.compile("Kavya Iyer"))).to_be_visible()
    page.goto(base + "/review")
    expect(page.get_by_role("heading", name="Review queue")).to_be_visible()
    expect(page.get_by_text("All clear", exact=False)).to_be_visible()
    page.goto(base + "/playground/text")
    expect(page.get_by_role("heading", name="Paste any record and watch it being protected")).to_be_visible()
    # Workspace metadata must not block the actual document list or empty state.
    page.route("**/api/workspace", lambda route: route.fulfill(status=503, content_type="application/json", body='{"detail":"Workspace temporarily unavailable"}'))
    page.goto(base + "/")
    expect(page.get_by_role("alert")).to_contain_text("Workspace temporarily unavailable")
    page.unroute("**/api/workspace")
    # Opening a tab must not execute a drill or trace, and data-bearing tabs
    # must reach a visible result rather than waiting indefinitely.
    page.goto(base + "/security")
    for tab, content in [("Alerts", "Security alerts"), ("Audit trail", "Events"),
                         ("Breach drill", "Simulate a stolen database and disk"),
                         ("Leak tracing", "Trace a protected export"),
                         ("Access model", "Role-based access with separation of duties")]:
        page.get_by_role("button", name=tab, exact=True).click()
        expect(page.get_by_role("heading", name=re.compile(re.escape(content))).first).to_be_visible(timeout=15000)
    page.goto(base + "/")
    expect(page.get_by_role("heading", name="Let's protect your first record, Kavya.")).to_be_visible()
    page.screenshot(path=str(output / f"{label}-welcome.png"), full_page=True, animations="disabled")
    page.locator('input[aria-label="Medical records"]').set_input_files(str(ROOT / "samples/discharge_summary.txt"))
    page.get_by_role("button", name="Protect 1 file", exact=True).click()
    page.wait_for_url(re.compile(r"/playground\?document=[a-f0-9]+$"))
    doc_id = parse_qs(urlparse(page.url).query)["document"][0]
    analysis_url = page.url
    expect(page.get_by_role("heading", name="Document Analysis")).to_be_visible()
    # Clearing the view must not delete the saved record or start another job.
    page.get_by_role("button", name="Discard from view").click()
    expect(page.get_by_role("heading", name="Select a document")).to_be_visible()
    page.reload()
    expect(page.get_by_role("heading", name="Select a document")).to_be_visible()
    assert [record["id"] for record in page.request.get(base + "/api/documents").json()] == [doc_id]
    expect(page.get_by_role("heading", name="Upload a record")).to_be_visible()
    page.goto(analysis_url)
    expect(page.get_by_role("button", name="New file")).to_be_visible()
    page.get_by_role("button", name="Switch to dark mode").click() if page.locator("html").get_attribute("data-theme") == "light" else page.get_by_role("button", name="Switch to light mode").click()
    selected_theme = page.locator("html").get_attribute("data-theme")
    expected_background = "rgb(243, 247, 253)" if selected_theme == "light" else "rgb(7, 17, 29)"
    page.wait_for_function("""expected => [document.documentElement, document.body, document.getElementById('root')]
        .every(element => getComputedStyle(element).backgroundColor === expected)""", arg=expected_background)
    # Both transitions must update the page canvas as well as its panels.
    page.get_by_role("button", name=f"Switch to {'light' if selected_theme == 'dark' else 'dark'} mode").click()
    other_background = "rgb(7, 17, 29)" if selected_theme == "light" else "rgb(243, 247, 253)"
    page.wait_for_function("""expected => [document.documentElement, document.body, document.getElementById('root')]
        .every(element => getComputedStyle(element).backgroundColor === expected)""", arg=other_background)
    page.get_by_role("button", name=f"Switch to {selected_theme} mode").click()
    page.wait_for_function("""expected => [document.documentElement, document.body, document.getElementById('root')]
        .every(element => getComputedStyle(element).backgroundColor === expected)""", arg=expected_background)
    page.goto(base + "/documents")
    page.goto(base + "/settings")
    page.goto(analysis_url)
    expect(page.get_by_role("heading", name="Document Analysis")).to_be_visible()
    page.reload()
    assert page.locator("html").get_attribute("data-theme") == selected_theme
    assert page.url == analysis_url
    assert len(page.request.get(base + "/api/documents").json()) == 1
    assert_fits(page)
    page.screenshot(path=str(output / f"{label}-analysis.png"), full_page=True, animations="disabled")
    page.get_by_role("link", name="Full record").click()
    doc_url = base + f"/documents/{doc_id}"
    page.wait_for_url(doc_url)
    expect(page.get_by_role("link", name="Review findings")).to_be_visible(timeout=30000)
    page.get_by_role("link", name="Review findings").click()
    expect(page.locator("main h1")).to_be_visible()
    # Shared review cards and headings must switch together in both themes.
    for theme, heading_color, card_color in [
        ("light", "rgb(14, 23, 36)", "rgba(249, 251, 254, 0.96)"),
        ("dark", "rgb(243, 247, 252)", "rgba(14, 25, 37, 0.96)"),
    ]:
        if page.locator("html").get_attribute("data-theme") != theme:
            page.get_by_role("button", name=f"Switch to {theme} mode").click()
        page.wait_for_function("""([heading, card]) => {
            const title = document.querySelector('main h1');
            const panel = document.querySelector('main section.ui-card');
            return title && panel && getComputedStyle(title).color === heading &&
                getComputedStyle(panel).backgroundColor === card;
        }""", arg=[heading_color, card_color])
    page.get_by_role("button", name="Confirm all").click()
    page.get_by_role("button", name="Submit and re-run protection").click()
    page.wait_for_url(doc_url)
    expect(page.get_by_role("button", name="Approve and release")).to_be_visible(timeout=30000)
    page.get_by_role("button", name="Approve and release").click()
    page.get_by_role("dialog").get_by_role("button", name=re.compile(r"Approve v\d+")).click()
    expect(page.get_by_role("dialog")).to_have_count(0)
    page.get_by_role("button", name="Download protected file").click()
    dialog = page.get_by_role("dialog")
    dialog.get_by_role("button", name="Internal team", exact=True).click()
    expect(dialog.get_by_label("Recipient")).to_have_value("Internal team")
    with page.expect_download() as event:
        dialog.get_by_role("button", name="Download", exact=True).click()
    protected = Path(event.value.path()).read_text(encoding="utf-8")
    assert "Sharma" not in protected and "Parkinson" in protected
    expect(page.get_by_role("dialog")).to_have_count(0)
    page.get_by_role("button", name="Original", exact=True).click()
    expect(page.locator("pre")).to_contain_text("Sharma")
    with page.expect_download() as event:
        page.get_by_role("button", name="Download original").click()
    assert "Sharma" in Path(event.value.path()).read_text(encoding="utf-8")
    expect(page.get_by_role("dialog")).to_have_count(0)
    assert_fits(page)
    page.screenshot(path=str(output / f"{label}-original.png"), full_page=True, animations="disabled")

    page.goto(base + "/settings/")
    expect(page.locator('aside[aria-label="Workspace navigation"]')).to_have_count(0)
    expect(page.get_by_role("button", name="Open navigation")).to_have_count(0)
    page.get_by_role("link", name="Back to workspace").click()
    page.wait_for_url(base + "/")
    expect(page.locator('aside[aria-label="Workspace navigation"]')).to_have_count(1)
    page.goto(base + "/settings")
    toggle = page.get_by_role("switch", name="Confirm password before accessing originals or deleting records")
    expect(toggle).to_have_attribute("aria-checked", "false")
    toggle.click()
    expect(toggle).to_have_attribute("aria-checked", "true")
    page.reload()
    expect(toggle).to_have_attribute("aria-checked", "true")
    assert page.request.get(base + f"/api/documents/{doc_id}/source").status == 403
    assert page.request.get(base + f"/api/documents/{doc_id}/findings").status == 403
    assert_fits(page)
    page.screenshot(path=str(output / f"{label}-settings.png"), full_page=True, animations="disabled")
    page.goto(doc_url)
    page.get_by_role("button", name="Original", exact=True).click()
    dialog = page.get_by_role("dialog")
    expect(dialog).to_be_visible()
    dialog.get_by_label("Password", exact=True).fill("wrong-password")
    dialog.get_by_role("button", name="Verify and continue").click()
    expect(dialog.get_by_role("alert")).to_contain_text("Re-authentication failed")
    dialog.get_by_label("Password", exact=True).fill(PASSWORD)
    dialog.get_by_role("button", name="Verify and continue").click()
    expect(page.get_by_role("dialog")).to_have_count(0)
    expect(page.locator("pre")).to_contain_text("Sharma")

    # Add/remove synthetic data while keeping a genuine upload intact.
    page.goto(base + "/settings")
    page.get_by_role("button", name="Add samples", exact=True).click()
    page.wait_for_function("async () => { const w = await (await fetch('/api/workspace')).json(); return w.sample_documents === 6 && !w.samples_loading; }", timeout=90000)
    page.reload()
    page.get_by_role("button", name="Remove 6", exact=True).click()
    expect(page.get_by_role("button", name="Add samples", exact=True)).to_be_visible()
    records = page.request.get(base + "/api/documents").json()
    assert [record["id"] for record in records] == [doc_id]
    page.goto(doc_url)
    page.get_by_role("button", name="Delete", exact=True).click()
    page.get_by_role("dialog").get_by_role("button", name="Delete permanently").click()
    page.wait_for_url(base + "/documents")
    expect(page.get_by_text("No records yet", exact=True)).to_be_visible()
    assert page.request.get(base + f"/api/documents/{doc_id}").status == 404
    assert page.request.get(base + "/api/security/audit/verify").json()["valid"] is True
    if viewport["width"] < 1024:
        page.get_by_role("button", name="Open navigation").click()
        expect(page.locator('aside[aria-label="Workspace navigation"]')).to_be_visible()
        page.locator('aside[aria-label="Workspace navigation"]').get_by_role("button", name="Close navigation").click()
        page.get_by_role("button", name="Account menu").click()
        page.get_by_role("menuitem", name="Settings", exact=True).click()
        expect(page.get_by_role("heading", name="Settings", exact=True)).to_be_visible()
        expect(page.get_by_role("button", name="Open navigation")).to_have_count(0)
    assert_fits(page)

    # Service errors must be visible, rather than looking like an empty workspace.
    page.route("**/api/documents/overview", lambda route: route.fulfill(status=503, content_type="application/json", body='{"detail":"Records temporarily unavailable"}'))
    page.goto(base + "/")
    expect(page.get_by_role("alert")).to_contain_text("Records temporarily unavailable")
    expect(page.get_by_role("heading", name="Let's protect your first record, Kavya.")).to_have_count(0)
    page.unroute("**/api/documents/overview")
    page.get_by_role("button", name="Try again").click()
    expect(page.get_by_role("heading", name="Let's protect your first record, Kavya.")).to_be_visible()
    assert not errors, errors
    print(f"PASS {label}: empty signup, review, own approval, protected download, originals, settings, password enforcement, samples, delete, errors and viewport")
    context.close()


def folder_automation(browser, base):
    context = browser.new_context(viewport={"width": 1440, "height": 900})
    context.route("https://identitytoolkit.googleapis.com/**", lambda route: route.abort())
    context.route("https://securetoken.googleapis.com/**", lambda route: route.abort())
    page = context.new_page()
    signup(page, base, "folder")
    with tempfile.TemporaryDirectory(prefix="medshield-folder-fixture-") as temp:
        folder = Path(temp) / "datasets"
        (folder / "nested").mkdir(parents=True)
        (folder / "one.csv").write_text("reading,unit\n37,celsius\n", encoding="utf-8")
        (folder / "nested" / "two.csv").write_text("reading,unit\n70,bpm\n", encoding="utf-8")
        page.locator('input[aria-label="Choose a folder of medical records"]').set_input_files(str(folder))
        expect(page.get_by_role("checkbox", name=re.compile("Automatically review and approve folder files"))).to_be_checked()
        page.get_by_role("button", name="Protect 2 files", exact=True).click()
        expect(page.get_by_text("2 of 2 finished · 2 approved · 0 need attention", exact=True)).to_be_visible(timeout=60000)
        records = page.request.get(base + "/api/documents").json()
        assert len(records) == 2 and all(record["state"] == "APPROVED_FOR_EXPORT" for record in records)
    context.close()
    print("PASS folder automation: nested CSV files are verified and approved independently")


def upload_retry(browser, base):
    context = browser.new_context(viewport={"width": 390, "height": 844})
    context.route("https://identitytoolkit.googleapis.com/**", lambda route: route.abort())
    context.route("https://securetoken.googleapis.com/**", lambda route: route.abort())
    page = context.new_page()
    signup(page, base, "retry")
    attempts = 0

    def once(route):
        nonlocal attempts
        if route.request.method != "POST":
            route.continue_()
            return
        attempts += 1
        if attempts == 1:
            route.fulfill(status=503, content_type="application/json", body='{"detail":"Upload temporarily unavailable"}')
        else:
            route.continue_()

    page.route("**/api/documents", once)
    page.locator('input[aria-label="Medical records"]').set_input_files([
        {"name": "one.txt", "mimeType": "text/plain", "buffer": b"Patient Name: Kiran Rao"},
        {"name": "two.txt", "mimeType": "text/plain", "buffer": b"No identifiers here."},
    ])
    page.get_by_role("button", name="Protect 2 files", exact=True).click()
    page.wait_for_url(re.compile(r"/playground\?document=[a-f0-9]+$"))
    # Keep the in-memory file queue by navigating within the app.
    page.get_by_role("button", name="Open navigation").click()
    page.get_by_role("link", name="Documents", exact=True).click()
    expect(page.get_by_role("button", name="Retry", exact=True)).to_be_visible()
    expect(page.get_by_role("link", name="Open record", exact=True)).to_have_count(1)
    page.get_by_role("button", name="Retry", exact=True).click()
    page.get_by_role("button", name="Protect 1 file", exact=True).click()
    page.wait_for_url(re.compile(r"/playground\?document=[a-f0-9]+$"))
    records = page.request.get(base + "/api/documents").json()
    assert len(records) == 2 and {d["name"] for d in records} == {"one.txt", "two.txt"}
    assert_fits(page)
    context.close()
    print("PASS multi-file queue: partial failure, retry and no duplicate successful upload")


def expired_session(browser, base):
    context = browser.new_context()
    context.route("https://identitytoolkit.googleapis.com/**", lambda route: route.abort())
    context.route("https://securetoken.googleapis.com/**", lambda route: route.abort())
    page = context.new_page()
    signup(page, base, "expired")
    page.route("**/api/documents", lambda route: route.fulfill(status=401, content_type="application/json", body='{"detail":"Session expired"}'))
    page.goto(base + "/documents")
    page.wait_for_url(re.compile(r"/login$"))
    expect(page.get_by_role("heading", name="Welcome back")).to_be_visible()
    context.close()
    print("PASS expired session returns to sign-in")


def slow_workspace(browser, base):
    context = browser.new_context()
    context.route("https://identitytoolkit.googleapis.com/**", lambda route: route.abort())
    context.route("https://securetoken.googleapis.com/**", lambda route: route.abort())
    page = context.new_page()
    signup(page, base, "slow-workspace")
    page.add_init_script("""(() => {
      const realFetch = window.fetch.bind(window);
      window.fetch = (input, init) => String(input).startsWith('/api/workspace')
        ? new Promise((resolve, reject) => setTimeout(() => realFetch(input, init).then(resolve, reject), 6000))
        : realFetch(input, init);
    })();""")
    page.goto(base + "/", wait_until="domcontentloaded")
    expect(page.get_by_role("heading", name="Let's protect your first record, Kavya.")).to_be_visible(timeout=4000)
    expect(page.get_by_role("button", name="Explore with sample records")).to_be_disabled()
    expect(page.get_by_role("button", name="Explore with sample records")).to_be_enabled(timeout=10000)
    context.close()
    print("PASS overview renders while workspace request is slow")


def deduplicated_alerts(browser, base):
    context = browser.new_context()
    context.route("https://identitytoolkit.googleapis.com/**", lambda route: route.abort())
    context.route("https://securetoken.googleapis.com/**", lambda route: route.abort())
    page = context.new_page()
    sign_in(page, base, "slow-workspace")
    requests = []
    page.on("request", lambda request: requests.append(request.url) if request.url.endswith("/api/security/alerts") else None)
    page.goto(base + "/security")
    expect(page.get_by_role("heading", name="Security alerts")).to_be_visible()
    assert len(requests) == 1, f"Expected one alerts request, got {len(requests)}"
    context.close()
    print("PASS concurrent alerts requests are deduplicated")


def navigation_samples(browser, base):
    context = browser.new_context(viewport={"width": 1440, "height": 900})
    context.route("https://identitytoolkit.googleapis.com/**", lambda route: route.abort())
    context.route("https://securetoken.googleapis.com/**", lambda route: route.abort())
    page = context.new_page()
    sign_in(page, base, "slow-workspace")
    samples = {"documents": [], "security": [], "overview": []}
    for _ in range(10):
        for key, label, title in [("documents", "Documents", "Records"),
                                  ("security", "Security Centre", "Assume breach. Detect it, limit it, trace it."),
                                  ("overview", "Overview", "Let's protect your first record, Kavya.")]:
            start = time.perf_counter()
            page.locator('aside[aria-label="Workspace navigation"]').get_by_role("link", name=label, exact=True).click()
            expect(page.get_by_role("heading", name=title, exact=True)).to_be_visible()
            if key == "documents":
                expect(page.get_by_text("No records yet", exact=True)).to_be_visible()
            elif key == "security":
                expect(page.get_by_role("heading", name="Security alerts")).to_be_visible()
            samples[key].append((time.perf_counter() - start) * 1000)
    for key, values in samples.items():
        values.sort()
        print(f"synthetic navigation {key}: n={len(values)} p50={statistics.median(values):.0f}ms "
              f"p95={values[math.ceil(len(values) * .95) - 1]:.0f}ms max={values[-1]:.0f}ms")
    context.close()


def trocr_image_flow(browser, base):
    context = browser.new_context(viewport={"width": 1440, "height": 900})
    context.route("https://identitytoolkit.googleapis.com/**", lambda route: route.abort())
    context.route("https://securetoken.googleapis.com/**", lambda route: route.abort())
    page = context.new_page()
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    signup(page, base, "trocr")
    page.locator('input[aria-label="Medical records"]').set_input_files(str(ROOT / "samples/handwritten_form.png"))
    page.get_by_role("button", name="Protect 1 file", exact=True).click()
    page.wait_for_url(re.compile(r"/playground\?document=[a-f0-9]+$"), timeout=30000)
    document_id = parse_qs(urlparse(page.url).query)["document"][0]
    expect(page.get_by_role("heading", name="Review Recommended")).to_be_visible(timeout=180000)
    detail = page.request.get(base + "/api/documents/" + document_id).json()
    assert detail["state"] == "REVIEW_PENDING"
    assert detail["summary"]["meta"]["handwriting_ocr"]["recognized_lines"] > 0
    page.get_by_role("button", name="Original", exact=True).click()
    page.get_by_text("Recognized text", exact=True).click()
    expect(page.locator("details pre")).to_contain_text("Priya", timeout=15000)
    assert not errors, errors
    context.close()
    print("PASS synthetic image upload, TrOCR, review state, original and recognized text")


def main():
    frontend = Path(os.environ.get("MEDSHIELD_E2E_FRONTEND", ROOT / "frontend/dist")).resolve()
    if not (frontend / "index.html").exists():
        raise RuntimeError("Build the console first: cd frontend && npm run build")
    with tempfile.TemporaryDirectory(prefix="sml-browser-") as temp:
        output = Path(os.environ.get("MEDSHIELD_E2E_OUTPUT", temp))
        output.mkdir(parents=True, exist_ok=True)
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        base = f"http://127.0.0.1:{port}"
        env = {**os.environ, "MEDSHIELD_DATA_DIR": temp, "MEDSHIELD_SEED_DEMO": "0", "MEDSHIELD_SANDBOX": os.environ.get("MEDSHIELD_E2E_SANDBOX", "0"),
               "MEDSHIELD_DATABASE_PROFILE": "local_offline", "MEDSHIELD_DATABASE_URL": "sqlite:///" + (Path(temp) / "e2e.db").as_posix(),
               "FIREBASE_PROJECT_ID": "", "MEDSHIELD_ALLOWED_ORIGINS": base, "MEDSHIELD_E2E_FRONTEND": str(frontend),
               "MEDSHIELD_DISABLE_RATE_LIMITS": "1"}
        with open(output / "server.log", "w") as log:
            runner = ("import os; from pathlib import Path; import uvicorn; import medshield.api.app as m; "
                      "m.FRONTEND = Path(os.environ['MEDSHIELD_E2E_FRONTEND']); "
                      "uvicorn.run(m.create_app(), host='127.0.0.1', port=int(os.environ['MEDSHIELD_E2E_PORT']))")
            env["MEDSHIELD_E2E_PORT"] = str(port)
            server = subprocess.Popen([os.environ.get("MEDSHIELD_PYTHON", sys.executable), "-c", runner],
                                      cwd=ROOT / "backend", env=env, stdout=log, stderr=log)
            try:
                deadline = time.monotonic() + 60
                while time.monotonic() < deadline:
                    try:
                        with urlopen(base + "/api/health", timeout=1) as response:
                            if response.status == 200:
                                break
                    except OSError:
                        if server.poll() is not None:
                            raise RuntimeError(f"Test server exited; see {output / 'server.log'}")
                        time.sleep(0.2)
                else:
                    raise RuntimeError("Test server startup timed out")
                with sync_playwright() as p:
                    options = {"executable_path": os.environ["MEDSHIELD_CHROMIUM"]} if os.environ.get("MEDSHIELD_CHROMIUM") else {}
                    browser = p.chromium.launch(**options)
                    try:
                        focus = os.environ.get("MEDSHIELD_E2E_FOCUS")
                        if focus == "trocr_image":
                            trocr_image_flow(browser, base)
                        elif focus == "session":
                            expired_session(browser, base)
                        elif focus == "folder":
                            folder_automation(browser, base)
                        elif focus != "fast_checks":
                            full_flow(browser, base, output, "desktop", {"width": 1440, "height": 900})
                            full_flow(browser, base, output, "mobile", {"width": 390, "height": 844})
                            upload_retry(browser, base)
                            folder_automation(browser, base)
                            expired_session(browser, base)
                        if focus not in ("session", "trocr_image", "folder"):
                            slow_workspace(browser, base)
                            deduplicated_alerts(browser, base)
                            navigation_samples(browser, base)
                    finally:
                        browser.close()
            finally:
                # Terminating a Windows parent does not terminate its spawned
                # OCR worker, which otherwise retains the temporary log handle.
                children = []
                if sys.platform == "win32":
                    import psutil
                    try:
                        children = psutil.Process(server.pid).children(recursive=True)
                        for child in children:
                            try:
                                child.terminate()
                            except psutil.NoSuchProcess:
                                pass
                    except psutil.NoSuchProcess:
                        pass
                server.terminate()
                try:
                    server.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    server.kill()
                    server.wait()
                if children:
                    _, alive = psutil.wait_procs(children, timeout=5)
                    for child in alive:
                        try:
                            child.kill()
                        except psutil.NoSuchProcess:
                            pass
                    psutil.wait_procs(alive, timeout=5)
                if sys.platform == "win32":
                    # Windows can release SQLite handles shortly after the server exits.
                    time.sleep(1)


if __name__ == "__main__":
    main()
