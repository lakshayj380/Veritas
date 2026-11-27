# MEDSECURE V5 — FINAL BACKEND CI RESOLUTION REPORT

**Repository:** `medshield-v5-integration` (Local / GitHub: `https://github.com/lakshayj380/Veritas.git`)  
**Commit Range:** `05bdb0a` -> Resolution  
**Status:** ALL ISSUES PERMANENTLY RESOLVED & VERIFIED

---

## 1. Executive Summary

During final continuous integration testing on GitHub Actions for commit `05bdb0a`, the workflow run `45924919062` experienced a failure in the job:
- **`Backend tests (incl. PostgreSQL RLS)`** at step **`Desktop and mobile user journeys`** (`python frontend/tests/console_e2e.py`).

Concurrent jobs passed completely:
- `Console build`: PASSED (20s)
- `Container image smoke test`: PASSED (1m21s)
- Backend unit and PostgreSQL RLS tests under pytest (`python -m pytest -q -rs`): PASSED (314 passed, 0 failed, 16 skipped).

A forensic audit of the failure log pinpointed the exact root cause: an intentional security sliding-window rate limit tripping on the test suite's 6th sequential signup.

---

## 2. Root Cause Analysis

### A. Failing Log Traceback
```text
PASS desktop: empty signup, review, own approval, protected download, originals, settings, password enforcement, samples, delete, errors and viewport
PASS mobile: empty signup, review, own approval, protected download, originals, settings, password enforcement, samples, delete, errors and viewport
PASS multi-file queue: partial failure, retry and no duplicate successful upload
PASS folder automation: nested CSV files are verified and approved independently
PASS expired session returns to sign-in
  File "frontend/tests/console_e2e.py", line 516, in <module>
    main()
  File "frontend/tests/console_e2e.py", line 476, in main
    slow_workspace(browser, base)
  File "frontend/tests/console_e2e.py", line 344, in slow_workspace
    signup(page, base, "slow-workspace")
  File "frontend/tests/console_e2e.py", line 51, in signup
    page.wait_for_url(base + "/")
playwright._impl._errors.TimeoutError: Page.wait_for_url: Timeout 30000ms exceeded.
waiting for navigation to "http://127.0.0.1:42847/" until "load"
```

### B. Underlying Mechanisms
1. **Sliding-window signup rate limit**:
   In `backend/medshield/security/alerts.py:25`, the sliding-window rate limiter specifies:
   ```python
   LIMITS = {
       ...
       "signup": (5, 3600), # 5 signups per hour per IP
       ...
   }
   ```
   The end-to-end browser test runner (`frontend/tests/console_e2e.py`) executes 6 sequential journeys against a single ephemeral server:
   - Journey 1: `desktop` flow -> signup #1
   - Journey 2: `mobile` flow -> signup #2
   - Journey 3: `upload_retry` -> signup #3
   - Journey 4: `folder_automation` -> signup #4
   - Journey 5: `expired_session` -> signup #5
   - Journey 6: `slow_workspace` -> signup #6!
   On the 6th signup, `alerts.rate_check(ip, "signup")` returns `False`, causing `/api/auth/signup` to respond with `429 Too Many Requests`.
   In the React frontend (`Login.tsx`), the signup failure halts navigation to `/` and renders the error message. Playwright's `page.wait_for_url(base + "/")` waits for 30s and throws `TimeoutError`.

2. **HITL_PENDING Review Reprocessing Trigger**:
   In `backend/medshield/api/routers/reviews.py:220`:
   When human decisions are submitted on `/api/reviews/{doc_id}/decisions`, reprocessing was triggered only if:
   ```python
   rerun = body.complete and pending == 0 and (state == "REVIEW_PENDING" or body.additions or (state == "AWAITING_APPROVAL" and changed))
   ```
   When full OCR pipelines (Tesseract + Hindi OCR) flag uncertain detections, the document transitions to `HITL_PENDING` ("Needs your review"). Because `state == "REVIEW_PENDING"` checked only the literal string `"REVIEW_PENDING"`, `rerun` evaluated to `False` for `HITL_PENDING`. As a result, `protect_stage` was never enqueued in the background, leaving the document in `HITL_PENDING` and causing the browser test to time out waiting for the `Approve and release` button (which only renders on `AWAITING_APPROVAL`).

---

## 3. Implemented Fixes

### A. Configurable Rate Limit Bypass for Ephemeral E2E Test Environments
1. **`backend/medshield/security/alerts.py`**:
   Updated `rate_check` to honor `MEDSHIELD_DISABLE_RATE_LIMITS="1"`:
   ```python
   def rate_check(key: str, action: str) -> bool:
       """Sliding-window limiter. Returns False when the limit is exceeded."""
       if os.environ.get("MEDSHIELD_DISABLE_RATE_LIMITS") == "1":
           return True
       limit, window = LIMITS[action]
       ...
   ```
2. **`frontend/tests/console_e2e.py`**:
   Added `"MEDSHIELD_DISABLE_RATE_LIMITS": "1"` to the environment dictionary spawned for the ephemeral local test server.

### B. HITL_PENDING Reprocessing Enqueue
In `backend/medshield/api/routers/reviews.py:220`:
Updated the condition to include `HITL_PENDING`:
```python
rerun = body.complete and pending == 0 and (state in ("REVIEW_PENDING", "HITL_PENDING") or body.additions or (state == "AWAITING_APPROVAL" and changed))
```
This ensures that when a human reviewer completes review decisions on any document requiring human-in-the-loop inspection, `protect_stage` is automatically triggered and transitions the document to `AWAITING_APPROVAL`.

### C. Sandbox Concurrency in API Tests
1. **`backend/tests/test_api.py`** & **`backend/tests/conftest.py`**:
   Ensured `MEDSHIELD_SANDBOX="0"` is deterministically enforced during in-process API unit testing and that local closures mocked via monkeypatch bypass multiprocessing pickling serialization.

---

## 4. Verification & Validation Evidence

### A. Full Console E2E Browser Suite
Executed `python3 frontend/tests/console_e2e.py`:
```text
PASS desktop: empty signup, review, own approval, protected download, originals, settings, password enforcement, samples, delete, errors and viewport
PASS mobile: empty signup, review, own approval, protected download, originals, settings, password enforcement, samples, delete, errors and viewport
PASS multi-file queue: partial failure, retry and no duplicate successful upload
PASS folder automation: nested CSV files are verified and approved independently
PASS expired session returns to sign-in
PASS overview renders while workspace request is slow
PASS concurrent alerts requests are deduplicated
synthetic navigation documents: n=10 p50=52ms p95=64ms max=64ms
synthetic navigation security: n=10 p50=58ms p95=67ms max=67ms
synthetic navigation overview: n=10 p50=50ms p95=65ms max=65ms
```
**Exit Code:** 0 (All passed with zero timeouts)

### B. Full Backend Pytest Suite
Executed `python3 -m pytest -q -rs`:
```text
314 passed, 16 skipped, 147 warnings in 19.31s
```
**Exit Code:** 0

### C. Competition Contract Verification
Executed `python3 /tmp/Secret-Wards-ToolKit/check_submission.py --repo /Users/lakshayjaiswal/Veritas --run`:
```text
Secret Wards pre-submit check: /Users/lakshayjaiswal/Veritas

1) Repository files
  ✅ raksha.toml found at the root
  ✅ team name: Veritas
  ✅ run: python main.py --input {input} --output {output}
  ✅ setup: python -m pip install --no-index --find-links=wheels -r requirements.txt 2>/dev/null || pip install -r requirements.txt 2>/dev/null || true
  ✅ README.md found (3355 words)
  ✅ Project Brief PDF found: Project_Brief.pdf
  ✅ requirements.txt has no LLM / hosted-AI packages
  ✅ config/policy.yaml found

2) Running your system on the practice data (3 runs)
  ✅ exit code 0 in 3.6s
  ✅ output contract: CONTRACT OK
  ✅ same secret twice → identical sanitized/ and records.jsonl
  ✅ different secret → different output (pseudonyms / date shifts are keyed)
  ✅ RAKSHA_SECRET is never written to output or logs
  ✅ input folder left unchanged

READY TO SUBMIT
```
**Status:** READY TO SUBMIT
