# MedSecure Practical Security Remediation Plan

**Document Version:** 1.0  
**Target:** MedSecure Application (Branch: `backend`)  
**Scope:** Actionable engineering roadmap to resolve all confirmed vulnerabilities and gaps discovered during the audit.  
**Instruction Note:** Architectural analysis and remediation specifications only; source code modifications are deferred until planning review is approved.

---

## Remediation Priority Matrix

| Item ID | Finding Title | Severity | Exploitability | Remediation Effort |
| :--- | :--- | :---: | :---: | :---: |
| **REM-01** | Stateless Local Session Token Invalidation at Logout | **P1 (High)** | Moderate | Low (Backend state check) |
| **REM-02** | Frontend NPM Dependencies with High-Severity Advisories | **P1 (High)** | Moderate | Low (Package version bump) |
| **REM-03** | Verifier Outcome Logic Masking Confirmed Leaks | **P2 (Medium)** | Low | Low (Reorder decision conditions) |
| **REM-04** | Verifier Incomplete on Missing Host OCR Binaries | **P2 (Medium)** | Low | Medium (Docker image packaging) |
| **REM-05** | SQLite Nested Write Lock Concurrency Deadlock | **P3 (Low)** | Low | Medium (Transaction re-entrancy) |

---

## 1. Remediation Item REM-01: Stateless Local Session Token Invalidation at Logout

### 1.1 What is wrong?
When a user logs out via `POST /api/auth/logout`, the server responds with a header clearing the `ms_session` cookie in the user's browser (`max_age=0`). However, because the JWT token is stateless and contains only an expiration time, the backend never records that the token was revoked. 

### 1.2 Why it is dangerous?
If an attacker intercepts or steals the `ms_session` cookie (via network snooping before HTTPS termination, browser memory inspection, or cross-site script access to an un-sanitized client), the attacker can continue making authenticated requests to protected endpoints even after the legitimate user has clicked "Log Out", until the token reaches its 30-minute expiry window.

### 1.3 Responsible File / Module
- `backend/medshield/security/auth.py`
- `backend/medshield/api/routers/auth.py`

### 1.4 Architectural Change Needed
Add a server-side invalidation checkpoint. The recommended lightweight pattern is to store a `revoked_before` timestamp on the `User` record in PostgreSQL/SQLite. When a user logs out, update `User.revoked_before = now()`. When decoding the token in `decode()`, if `token.iat < user.revoked_before`, reject the session as expired.

### 1.5 How to Implement the Fix
1. In `medshield/storage/db.py`, add a `revoked_before: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)` column to `User`.
2. In `medshield/api/routers/auth.py:logout`:
   ```python
   @router.post("/logout")
   def logout(response: Response, p: Principal = Depends(principal)):
       with session(p.tenant_id, write_lock=True) as s:
           u = s.get(User, p.user_id)
           if u is not None:
               u.revoked_before = now()
           audit.record(s, p.tenant_id, p.user_id, p.role, "auth.logout", p.user_id, "success")
       ...
   ```
3. In `medshield/api/deps.py:principal`:
   Check that `p.issued_at >= int(u.revoked_before.timestamp())`. If not, raise `HTTPException(401, "Session has been revoked")`.

### 1.6 Affected Functionality
Only active local user sessions logging out will be affected; Firebase authentication sessions already use Firebase Admin SDK refresh token revocation (`firebase.revoke(uid)`).

### 1.7 How to Test the Fix
1. Log in via `POST /api/auth/login`. Save the returned `ms_session` cookie.
2. Call `POST /api/auth/logout`.
3. Immediately call `GET /api/auth/me` with the saved cookie.
4. Verify that the response returns `HTTP 401 Unauthorized`.

### 1.8 How to Prevent Regression
Add an automated regression test in `backend/tests/test_security_regressions.py` asserting that replayed tokens after logout fail with HTTP 401.

---

## 2. Remediation Item REM-02: Frontend NPM Vulnerabilities

### 2.1 What is wrong?
`npm audit` detected 10 package vulnerabilities (9 high, 1 moderate) in the frontend application tree:
- `@remix-run/router` (<=1.23.2): Open Redirect & XSS (GHSA-2w69-qvjg-hvjx, GHSA-2j2x-hqr9-3h42)
- `postcss` (<=8.5.22): Source map path traversal & CSS stringify unescaped style XSS (GHSA-qx2v-qp2m-jg93, GHSA-6g55-p6wh-862q)
- `@grpc/grpc-js` (<=1.13.5): Certificate authority bypass configuration vulnerability (GHSA-m9gg-hp2v-232j)
- `esbuild` (<=0.24.2): Dev server origin request leak (GHSA-67mh-4wv8-2f99)

### 2.2 Why it is dangerous?
Open redirect vulnerabilities in router libraries allow attackers to craft phishing links on the trusted hospital domain that redirect victims to external credential harvesting sites. PostCSS source map traversal vulnerabilities can disclose sensitive build-time file contents.

### 2.3 Responsible File / Module
- `frontend/package.json`
- `frontend/package-lock.json`

### 2.4 Architectural Change Needed
Update direct and transitive dependency versions to securely patched releases that maintain API compatibility with React 18.3 and Vite 5.4.

### 2.5 How to Implement the Fix
In `frontend/package.json`:
- Bump `react-router-dom` to `^6.30.6`
- Bump `postcss` to `^8.5.33`
- Run `npm audit fix` in `frontend/`
- Rebuild production bundle: `npm run build`

### 2.6 Affected Functionality
React Router navigation and CSS build pipeline. No breaking UI changes are introduced within the 6.x semantic version range.

### 2.7 How to Test the Fix
1. Execute `cd frontend && npm audit`. Verify 0 vulnerabilities reported.
2. Execute `npm run build` and `npm run typecheck` to confirm clean compilation.
3. Smoke-test console navigation across Dashboard, Documents, Review, Security, and Benchmark pages.

### 2.8 How to Prevent Regression
Incorporate `npm audit --audit-level=high` as a required quality gate in `.github/workflows/ci.yml`.

---

## 3. Remediation Item REM-03: Verifier Outcome Logic Masking Confirmed Leaks

### 3.1 What is wrong?
In `backend/medshield/verify/verifier.py`, the `decide()` function prioritizes check execution status (`error` or `skipped`) before evaluating detected security issues:
```python
def decide(checks: list[CheckResult], issues: list[Issue]) -> Outcome:
    if any(c.required and c.status in ("error", "skipped") for c in checks):
        return Outcome.INCOMPLETE
    if any(i.severity == "leak" for i in issues):
        return Outcome.LEAK
    if any(i.severity == "review" for i in issues):
        return Outcome.HITL
    return Outcome.PASSED
```

### 3.2 Why it is dangerous?
If a document contains a confirmed, unredacted patient identifier (e.g. caught by exact keyed-hash canary matching), but a subsequent check (like OCR) fails or is skipped, the document's overall outcome is reported as `VERIFICATION_INCOMPLETE` instead of `LEAK_DETECTED`. While the document is still blocked from export under fail-closed principles, the system treats a critical data leak as an infrastructure timeout, which:
- Fails to alert the security team of a true redaction failure.
- May trigger benign automated reprocessing retries instead of immediate quarantine and incident logging.

### 3.3 Responsible File / Module
- `backend/medshield/verify/verifier.py`
- `backend/tests/test_documents.py:59`

### 3.4 Architectural Change Needed
Strictly order security decision logic by threat severity: Confirmed Leaks (`LEAK_DETECTED`) must take precedence over Incomplete Checks (`VERIFICATION_INCOMPLETE`).

### 3.5 How to Implement the Fix
Modify `medshield/verify/verifier.py`:
```python
def decide(checks: list[CheckResult], issues: list[Issue]) -> Outcome:
    # 1. Any confirmed leak is an immediate security failure, regardless of other check errors
    if any(i.severity == "leak" for i in issues):
        return Outcome.LEAK
    # 2. Incomplete or failed checks prevent passing
    if any(c.required and c.status in ("error", "skipped") for c in checks):
        return Outcome.INCOMPLETE
    # 3. Uncertain findings route to human review
    if any(i.severity == "review" for i in issues):
        return Outcome.HITL
    return Outcome.PASSED
```

### 3.6 Affected Functionality
Fixes test `test_verifier_blocks_metadata_and_attachments` in `backend/tests/test_documents.py`. Any document with an identified leak will now be immediately flagged as a `LEAK` even if OCR is disabled.

### 3.7 How to Test the Fix
Run `pytest tests/test_documents.py -k test_verifier_blocks_metadata_and_attachments`.

### 3.8 How to Prevent Regression
Add unit tests verifying that a synthetic document with 1 leak and 1 errored check always resolves to `Outcome.LEAK`.

---

## 4. Remediation Item REM-04: Host OCR Binary Packaging for Structural PDF Verification

### 4.1 What is wrong?
`medshield.formats.documents` and `medshield.verify.verifier` utilize PyTesseract to OCR rendered pages of protected PDFs to confirm no text remains hidden beneath opaque vector rectangles. On host environments without the system `tesseract` binary installed, `pytesseract` raises `FileNotFoundError`, causing the structural OCR check to be marked as `skipped` or `error`. This causes tests `test_digital_pdf_is_redacted_scrubbed_and_verified` to fail on non-containerized hosts.

### 4.2 Why it is dangerous?
Without OCR verification, an attacker who crafts a malicious PDF with transparent overlay layers or text hidden under non-rasterized elements could bypass visual inspection.

### 4.3 Responsible File / Module
- `Dockerfile`
- `Makefile`
- `backend/medshield/formats/documents.py`

### 4.4 Architectural Change Needed
1. Package `tesseract-ocr`, `tesseract-ocr-eng`, `tesseract-ocr-hin` into the production Dockerfile and development setup script.
2. In `documents.py`, when `pytesseract` is unavailable on developer workstations, gracefully identify whether the document is digital-native or scanned before marking OCR as mandatory.

### 4.5 How to Implement the Fix
In `Dockerfile`:
```dockerfile
RUN apt-get update && apt-get install -y --no-install-recommends \
    tesseract-ocr \
    tesseract-ocr-hin \
    tesseract-ocr-eng \
    && rm -rf /var/lib/apt/lists/*
```
For local macOS development, update `Makefile`:
```makefile
setup:
    brew install tesseract tesseract-lang || true
```

### 4.6 Affected Functionality
Restores clean passing status to `test_documents.py`.

### 4.7 How to Test the Fix
Verify with `which tesseract` followed by `pytest tests/test_documents.py`.

---

## 5. Remediation Item REM-05: SQLite Nested Write Lock Deadlock

### 4.1 What is wrong?
In `medshield.storage.db:session`, when SQLite is used, requesting a write lock (`write_lock=True`) executes `BEGIN IMMEDIATE`. When a function (like `create_export`) that opens `with session(tenant, write_lock=True)` is called from within an existing caller that already has an open `session()` block on SQLite, SQLite raises `sqlite3.OperationalError: database is locked`.

### 4.2 Why it is dangerous?
Causes unexpected runtime crashes and 500 errors during export generation or audit record creation in local standalone environments.

### 4.3 Responsible File / Module
- `backend/medshield/storage/db.py`

### 4.4 Architectural Change Needed
Implement re-entrant session context awareness. If the current thread already owns an active session for the tenant, reuse the existing transaction rather than attempting a second `BEGIN IMMEDIATE`.

### 4.5 How to Implement the Fix
In `medshield/storage/db.py`: Use a thread-local variable to track the active session. If an active session exists on the current thread, yield the existing session without executing a secondary `BEGIN IMMEDIATE`.

### 4.6 How to Test the Fix
Execute nested transaction test in pytest.
