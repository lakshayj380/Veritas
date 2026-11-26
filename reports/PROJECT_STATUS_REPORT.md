# MedSecure Project Status & Technical Health Report

**Assessment Date:** 2026-11-24  
**Audit Scope:** MedSecure (Repository root: `/Users/lakshayjaiswal/Medical Pll`, Branch: `backend`)  
**Auditor Roles:** Chief Technology Officer / Principal AppSec Architect / Senior QA & Reliability Engineer  
**Classification:** Internal Engineering Deliverable  

---

## 1. Executive Summary

MedSecure is a privacy-preserving medical document de-identification system specifically designed for messy, multilingual Indian medical records without generative AI or external LLM dependencies.

An exhaustive technical health audit of the actual code repository was performed. The implementation exhibits a strong core cryptographic architecture, a deterministic multi-layer PII detection engine, and an independent three-way verifier. However, there are significant divergence points between the design blueprint and the actual codebase, notable environment dependencies (such as missing host Tesseract binaries that trigger fail-closed verifier rejections), single-writer SQLite deadlocks under concurrent write-locked sessions, and dependency-level vulnerabilities in the React frontend.

| Overall Health Dimension | Status | Key Observation |
| :--- | :--- | :--- |
| **Backend Core & API** | **WORKING / HARDENED** | FastAPI 0.165 + Pydantic v2 + SQLite/Postgres. Strict RBAC, envelope encryption, tamper-evident hash-chained audit logging, honeytokens. |
| **Detection Pipeline** | **WORKING** | 11 deterministic detection layers + Indic transliteration + fuzzy matching + date shifting. |
| **Verification & Gate** | **PARTIALLY WORKING** | Three-way verifier fail-closed logic works, but missing host OCR causes digital PDF verification to stall at `VERIFICATION_INCOMPLETE`. |
| **Frontend Console** | **WORKING** | React 18.3 + Tailwind CSS + Vite 5.4. Unified single-page application connecting to API. |
| **Authentication System** | **WORKING (HYBRID)** | Local scrypt + session cookie, and Firebase Authentication via Firebase Admin SDK + client Web SDK. |
| **Worker / Queue Stack** | **PARTIALLY WORKING** | Celery / Redis stack documented in blueprint is replaced in this branch with `multiprocessing` worker process pools and FastAPI background tasks. |
| **Test Suite Coverage** | **92.6% PASS RATE** | 100 passed, 2 failed (due to missing OCR binary), 6 skipped out of 108 automated pytest units. |

---

## 2. Actual Repository Architecture

The repository deviates from a distributed microservice setup (Celery + Redis + MinIO + Vault) into a self-contained, low-footprint application architecture capable of running both containerized (via Docker Compose) and standalone:

```
[ Browser / React Console ] 
        | (HTTP: 5173 / 8000, Vite Dev or Static SPA)
        v
[ FastAPI API Layer (medshield.api) ]
   ├── Authentication Middleware (JWT / Firebase Session / CSRF Double-Submit)
   ├── Security Headers Middleware (CSP, COOP, HSTS, X-Frame-Options: DENY)
   ├── RBAC & Object-Level Permission Guards
   └── Audit Logging & Intrusion Detection (Honeytokens, sliding-window rate limiters)
        |
   +----+-----------------------------+-----------------------------+
   |                                  |                             |
   v                                  v                             v
[ Storage Layer ]             [ Worker / Sandbox ]         [ Key Hierarchy ]
 ├── Metadata & State (DB)     ├── Spawned process pool     ├── LocalKeyProvider (HKDF-SHA256)
 │    ├── SQLite 3 (standalone)│    (multiprocessing)       │    ├── Master Key (0600 file / env)
 │    └── PostgreSQL 16 (RLS)  ├── RLIMIT_AS (4GB limit)    │    └── Tenant KEKs (versioned)
 └── Encrypted Blobs           ├── RLIMIT_FSIZE (256MB)     └── VaultTransitKeyProvider
      ├── AES-256-GCM cipher   └── Wall-clock timeout (180s)     (Optional HashiCorp Vault)
      └── 0600 storage/blobs
```

### Communication Flow Summary:
1. **Frontend to Backend:** Axios/fetch client using HttpOnly session cookies (`ms_session` / `ms_firebase`) with double-submit `ms_csrf` cookie + `x-csrf-token` header.
2. **API to Database:** SQLAlchemy 2.0 ORM connecting to SQLite (`backend/data/medshield.db`) by default or PostgreSQL with Row-Level Security if `MEDSHIELD_DATABASE_URL` is set.
3. **API to File Storage:** Encrypted object store (`medshield.storage.blobs`), where plaintext is sealed using AES-256-GCM with a unique 256-bit DEK per object. DEKs are wrapped with tenant KEKs and persisted in `object_keys` table.
4. **Worker Process:** `medshield.sandbox` maintains a warm worker process pool using `multiprocessing.get_context("spawn")`, applying Linux memory limits and dropping network access where kernel allows.

---

## 3. Actual Technology Stack

| Component | Blueprint Specification | Actual Implementation in Repository | Divergence / Status |
| :--- | :--- | :--- | :--- |
| **Language & Runtime** | Python 3.11 | Python 3.11 (`/opt/homebrew/bin/python3.11`) | Matched |
| **API Framework** | FastAPI | FastAPI 0.165.0 + Starlette 1.10.0 + Uvicorn 0.54.0 | Matched |
| **Data Validation** | Pydantic v2 | Pydantic 2.14.4 + pydantic-core 2.50.5 | Matched |
| **Database** | PostgreSQL 16 with RLS | Dual-mode: SQLite (local default) / PostgreSQL 16 with RLS (`deploy/postgres/10-app-role.sh`) | Fully supported; running on SQLite locally |
| **Task Queue** | Celery + Redis | `multiprocessing` worker process pool (`medshield.sandbox`) + FastAPI `BackgroundTasks` | Diverged: Celery/Redis replaced by process pool |
| **Object Storage** | MinIO (S3) | Local filesystem encrypted blob store (`medshield.storage.blobs`) with AES-256-GCM | Diverged: MinIO replaced by local encrypted blobs |
| **Key Management** | HashiCorp Vault Transit | Hybrid: `LocalKeyProvider` (HKDF-SHA256) default; `VaultTransitKeyProvider` via Docker profile | Matched |
| **Frontend UI** | React + Tailwind CSS | React 18.3.1 + Tailwind CSS 3.4.15 + Vite 5.4.11 | Matched |
| **PDF Processing** | PyMuPDF + PDF.js | PyMuPDF (fitz) 2.1 + native canvas preview | Matched |
| **PII Detection** | Presidio + spaCy | Deterministic 11-layer engine + spaCy 3.8.18 (optional discriminative NER) | Matched; no LLM dependency |
| **OCR Engine** | PaddleOCR / Tesseract | PyTesseract 0.3.13 (requires host `tesseract` binary) | Host binary missing on local machine |
| **Test Framework** | Pytest + Hypothesis | Pytest 9.2.0 | Matched |

---

## 4. Feature Implementation & Blueprint Compliance Matrix

Statuses used:
- **VERIFIED:** Implementation exists and automated tests confirm it.
- **PARTIALLY VERIFIED:** Some functionality works, but requirements remain incomplete.
- **FAILED:** Implementation exists but does not behave correctly.
- **NOT IMPLEMENTED:** Required blueprint functionality is absent.
- **NOT TESTED:** Evidence is insufficient in current environment.
- **ROADMAP:** Explicitly planned for a later version.

| Feature | Priority | Expected Behavior | Actual Status | Evidence | Required Action |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Text Ingestion** | MUST BUILD | Parse .txt clinical notes | **VERIFIED** | `tests/test_core.py`, `samples/discharge_summary.txt` | None |
| **CSV Ingestion** | MUST BUILD | Column profiling, cell-level PII detection | **VERIFIED** | `tests/test_documents.py`, `samples/registry_messy.csv` | None |
| **PDF Ingestion & Redaction** | MUST BUILD | True vector/stream redaction + text layer scrub | **PARTIALLY VERIFIED** | Redaction works; verification incomplete when OCR missing (`test_documents.py:38`) | Install `tesseract` or make OCR optional fallback |
| **HL7 & FHIR Parsing** | BUILD LIGHT | Ingest ADT messages & FHIR JSON bundles | **VERIFIED** | `samples/adt_admission.hl7`, `samples/patient_bundle.fhir.json` | None |
| **11 Detection Layers** | MUST BUILD | Regex, checksums, gazetteers, dates, Indic script | **VERIFIED** | `medshield.detection`, `tests/test_core.py` (20 passed) | None |
| **Name Propagation & Indic Phonetics** | MUST BUILD | Transliteration, soundex, fuzzy name match across document | **VERIFIED** | `medshield.detection.names`, `tests/test_names.py` (13 passed) | None |
| **Consistent Surrogates** | MUST BUILD | Deterministic pseudonym replacement per patient | **VERIFIED** | `medshield.protect.surrogates`, `tests/test_protect_verify.py` | None |
| **Per-Patient Date Shifting** | MUST BUILD | Preserves intervals, shifts anchor date | **VERIFIED** | `medshield.protect.dates`, `tests/test_protect_verify.py` | None |
| **Three-Way Verifier** | MUST BUILD | Canaries + alternate detector + structural scan | **PARTIALLY VERIFIED** | `verifier.py`: Canary and Alternate pass; structural OCR check fails when host binary absent | Adjust `decide()` to separate dependency errors from true leaks |
| **Fail-Closed Export Gate** | MUST BUILD | Block download unless `APPROVED_FOR_EXPORT` and hash matches | **VERIFIED** | `TEST-EXPORT-01` BLOCKED; `services.py:491` | None |
| **Envelope Encryption (AES-256-GCM)** | MUST BUILD | Unique DEK per object, AAD bound to tenant/doc | **VERIFIED** | `TEST-CRYPTO-01`, `TEST-CRYPTO-02` BLOCKED; `crypto.py` | None |
| **PostgreSQL RLS** | MUST BUILD | DB-level row security forced on app role | **PARTIALLY VERIFIED** | `deploy/postgres/10-app-role.sh` exists, `test_rls.py` ready; skipped on local SQLite | Test with external Postgres in CI |
| **Role-Based Access Control** | MUST BUILD | Clinician, Reviewer, PO, Admin, Auditor separation | **VERIFIED** | `TEST-RBAC-01`, `TEST-RBAC-02`, `TEST-RBAC-03` BLOCKED | None |
| **Hash-Chained Audit Log** | MUST BUILD | Tamper-evident SHA-256 append-only chain | **VERIFIED** | `TEST-AUDIT-01` BLOCKED; detected tampering at seq 2 | None |
| **Honeytokens** | MUST BUILD | Decoy records raise alert on access | **VERIFIED** | `TEST-HONEY-01` BLOCKED; raised `honeytoken_access` | None |
| **QR Code Removal** | BUILD LIGHT | Detect and scrub QR codes from PDFs/scans | **VERIFIED** | `medshield.formats.pdf`, `test_documents.py` | None |
| **Per-Recipient Fingerprinting** | BUILD LIGHT | Watermarking/custom surrogates per export recipient | **VERIFIED** | `services.py:512`, `tests/test_api.py` | None |
| **Log Self-Scrubbing** | BUILD LIGHT | Intercept logs and strip Aadhaar/names | **VERIFIED** | `TEST-LOG-01` BLOCKED; `medshield.security.logscrub` | None |
| **Crypto-Shredding** | BUILD LIGHT | Delete DEK to render ciphertext permanently unreadable | **VERIFIED** | `TEST-CRYPTO-03` BLOCKED; `blobs.shred_document` | None |
| **WebAuthn / Passkeys** | ROADMAP | Hardware token MFA | **ROADMAP** | Not in codebase | Plan for future milestone |
| **WORM Audit Storage** | ROADMAP | Write-once-read-many immutable storage | **ROADMAP** | Audit log uses hash-chaining, not hardware WORM | Plan for future milestone |
| **Celery / Redis Stack** | ROADMAP / DIVERGED | Asynchronous distributed broker | **NOT IMPLEMENTED** | Replaced by `multiprocessing` worker pool in `sandbox.py` | Update docs to match actual architecture |

---

## 5. Automated Test Results

Test Command: `pytest tests -v`  
Output File: `reports/security-evidence/pytest_summary.txt`

| Test Suite | Total | Passed | Failed | Skipped | Notes |
| :--- | :---: | :---: | :---: | :---: | :--- |
| `tests/test_api.py` | 32 | 32 | 0 | 0 | Full API lifecycle and authorization endpoints pass |
| `tests/test_core.py` | 20 | 20 | 0 | 0 | Ingestion, normalization, regex & rule detection pass |
| `tests/test_documents.py` | 9 | 5 | 2 | 2 | 2 failures due to missing host `tesseract` binary |
| `tests/test_firebase_integration.py` | 3 | 3 | 0 | 0 | Mocked admin boundary, session cookie, conflict handling pass |
| `tests/test_names.py` | 13 | 13 | 0 | 0 | Indic phonetics, transliteration & fuzzy propagation pass |
| `tests/test_protect_verify.py` | 24 | 24 | 0 | 0 | Transformation policies, canaries & date shifting pass |
| `tests/test_rls.py` | 4 | 0 | 0 | 4 | Skipped (requires `MEDSHIELD_TEST_PG_ADMIN_URL` PostgreSQL instance) |
| `tests/test_security_regressions.py` | 3 | 3 | 0 | 0 | Security regressions (path traversal, token format) pass |
| **Total** | **108** | **100** | **2** | **6** | **92.6% pass rate** |

---

## 6. Broken & Missing Functionality

### Broken Functionality:
1. **PDF Structural Verification without Host Tesseract:**
   - **File:** [backend/medshield/verify/verifier.py](file:///Users/lakshayjaiswal/Medical%20Pll/backend/medshield/verify/verifier.py#L174-L181)
   - **Defect:** When `tesseract` is absent from the host OS, the structural OCR verification check is recorded as `error` or `skipped`. The function `decide()` evaluates `if any(c.required and c.status in ('error', 'skipped')): return Outcome.INCOMPLETE`. As a consequence, valid digital PDFs cannot reach `PASSED_REQUIRED_CHECKS`.
2. **SQLite Lock Deadlock on Nested Write Transactions:**
   - **File:** [backend/medshield/storage/db.py](file:///Users/lakshayjaiswal/Medical%20Pll/backend/medshield/storage/db.py#L274)
   - **Defect:** In standalone mode with SQLite, invoking `with session(tenant, write_lock=True)` inside a function that was already called from an active `with session()` block raises `sqlite3.OperationalError: database is locked` because SQLite does not support recursive or nested `BEGIN IMMEDIATE` transactions on the same connection.
3. **Stateless Local Session Logout Invalidation:**
   - **File:** [backend/medshield/security/auth.py](file:///Users/lakshayjaiswal/Medical%20Pll/backend/medshield/security/auth.py#L83-L90)
   - **Defect:** Calling `/api/auth/logout` clears client cookies via HTTP headers, but does not add the token identifier or user logout epoch to a server-side revocation list. An attacker who has stolen the `ms_session` cookie can replay it until the 30-minute expiration.

### Missing Functionality:
1. **Asynchronous Distributed Broker (Celery / Redis):**
   - The project blueprint and OCR document reference Celery workers and Redis. In this branch, jobs run in-process using background threads and `multiprocessing.ProcessPoolExecutor`.
2. **MinIO Object Storage:**
   - Mentioned in the design overview; replaced in practice by local filesystem encrypted blobs (`/backend/data/blobs`).
3. **Admin UI for Revocation / Active Sessions:**
   - Administrators cannot view active sessions or force-revoke compromise tokens from the management console.

---

## 7. Performance & Reliability Concerns

1. **OCR Latency on CPU:**
   - Rendering multi-page PDFs to high-resolution PNGs and running PyTesseract OCR on CPU adds 2–6 seconds per page. In bulk processing, this will block worker pool execution.
2. **Single SQLite Database in Production Deployment:**
   - If deployed with SQLite rather than PostgreSQL, concurrency is severely limited due to table/file locks. PostgreSQL with RLS must be mandated in production.
3. **Frontend Vulnerabilities in Bundled NPM Packages:**
   - 10 vulnerabilities flagged by `npm audit` in `@grpc/grpc-js`, `@remix-run/router`, `postcss`, and `esbuild`.

---

## 8. Recommended Implementation Priorities

1. **P0 (Immediate):**
   - Install `tesseract` binary in the container/runtime image to unblock the 2 failing PDF verification tests.
   - Separate dependency missing checks from security failures in `verifier.py` so true leaks are never masked as `INCOMPLETE`.
2. **P1 (High):**
   - Implement server-side JWT session invalidation for local authentication.
   - Upgrade vulnerable frontend npm packages (`@remix-run/router`, `postcss`, `esbuild`).
3. **P2 (Medium):**
   - Resolve SQLite nested transaction deadlocks for smooth local and single-node evaluation.
   - Add automated CI pipeline step running `test_rls.py` against a disposable PostgreSQL service container.
