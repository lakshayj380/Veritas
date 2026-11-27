# MedSecure — Comprehensive Technical Audit & Hackathon Compliance Verification

**Assessment Date:** 2026-11-27  
**Project Name:** MedSecure (`medshield-v5` / Veritas)  
**Workspace Root:** `/Users/lakshayjaiswal/Veritas`  
**Git Branch / Commit:** `main` (`04a31607d1`)  
**Auditor Roles:** Senior Full-Stack Architect, Senior Backend Engineer, Senior Frontend Engineer, Senior Cybersecurity Engineer, Penetration Tester, Privacy Engineer, Healthcare Data Specialist, QA Automation Engineer, DevOps Engineer, Hackathon Technical Evaluator.

---

## 1. Executive Summary

MedSecure is an offline privacy-preserving medical document de-identification and pseudonymization system targeting Track 3 (*Secret Wards*) of the Secret Wards hackathon. The codebase consists of two distinct components:
1. **The Hackathon Competition CLI** (`main.py` -> `backend/medshield/competition.py`, declared in `raksha.toml`): A standalone offline CLI adapter designed to process synthetic records (`--input <dir> --output <dir>`), link cross-hospital patient identities, apply pseudonymization, and generate the mandatory output contract (`output/sanitized/`, `output/report.json`, `output/records.jsonl`).
2. **The Full-Stack Hospital Web Console** (FastAPI backend in `backend/medshield/api/` + React 18 TypeScript frontend in `frontend/`): A web application featuring document lifecycle management, human-in-the-loop review workspaces, envelope AES-256-GCM encryption, tamper-evident hash-chained audit logging, honeytokens, breach drills, and team RBAC.

### Overall Status: **HIGH RISK / NOT CURRENTLY SUBMISSION-READY**

While the project exhibits exceptionally thoughtful architectural designs and rigorous cryptographic foundations in its documentation and backend code, **the application in its current state cannot execute out of the box in the judging environment, and the competition adapter contains severe structural gaps**:
- **Environment & Dependency Blocker:** Running `python main.py --help` fails immediately with `ModuleNotFoundError: No module named 'rapidfuzz'`. The virtual environment referenced in previous test runs (`/Users/lakshayjaiswal/Medical Pll/.venv`) was not cloned into the workspace, leaving standard Python 3.14 without required dependencies (`rapidfuzz`, `indic-transliteration`, `pytest`, `pymupdf`, `cryptography`, `openpyxl`). Under the strict offline constraint, `pip install -r requirements.txt` cannot fetch packages without pre-bundled wheels.
- **Official Format Noncompliance (FHIR & Nested JSON):** The competition adapter (`competition.py` lines 199–214, 385–386) **explicitly raises `ValueError("fhir_not_verified")` and quarantines all FHIR R4 documents**, despite FHIR R4 being a mandatory format in the problem statement. Furthermore, any nested JSON containing common properties like `id`, `identifier`, `url`, or numeric identifiers $\ge 6$ digits is rejected with `json_identity_surface` and quarantined.
- **Narrow Patient Linkage Logic:** Cross-hospital patient linkage in `competition.py` is restricted exclusively to CSV/TSV files containing explicit columns matching `(AADHAAR, DATE_OF_BIRTH, PATIENT_NAME)`. Singletons, JSON records, plain-text notes, records linked by ABHA ID / UHID / Phone / Relative references, and dates not formatted as strict `%Y-%m-%d` receive `patient: null`.
- **Frontend Disconnection:** In the `frontend/` directory, `node_modules` does not exist (`npm list` shows 17 unmet dependencies), and multiple pages (`Review.tsx`, `Security.tsx`) lack complete error recovery and live state sync with backend services.

---

## 2. Repository Inventory & Architecture

### 2.1 Technology Stack
- **Languages:** Python 3.11+ (runtime Python 3.14.3 detected on host), TypeScript / JavaScript (Node v24.21.0, npm 11.19.0).
- **Backend Framework:** FastAPI 0.115+, Pydantic v2, Uvicorn, SQLAlchemy 2.0 (with SQLite local file / PostgreSQL / Neon RLS support).
- **Frontend Framework:** React 18.3, Vite 5.4, Tailwind CSS 3.4, Lucide React, Lenis.
- **NLP & Detection:** 11-layer deterministic engine (`backend/medshield/detection/`): Unicode NFKC normalizer, OCR repair, script detection (9 Indic scripts), Indic transliteration, regex pattern validators (Verhoeff checksum for Aadhaar, PAN structure, etc.), multilingual label anchors, Indian name/surname gazetteer with Soundex-like phonetic keys, clinical terms dictionary, entity propagation, and candidate fusion.
- **Cryptography:** AES-256-GCM envelope encryption (`cryptography.hazmat`), HMAC-SHA256 (`hashlib`, `hmac`), PBKDF2/scrypt password hashing (`hashlib.scrypt`, Argon2id fallback), SHA-256 hash chains (`backend/medshield/security/audit.py`).
- **Parsers:** PyMuPDF (`fitz`), Pillow, OpenCV headless, Pytesseract, OpenPyXL, Python standard `csv`, `json`.

### 2.2 Entry Points & Manifests
| Purpose | Path | Status | Observations |
|---|---|---|---|
| Competition CLI | `main.py` -> `backend/medshield/competition.py` | Failing on import | Missing `rapidfuzz` in current environment. Quarantines FHIR R4 and JSON. |
| Competition Manifest | `raksha.toml` | Incomplete setup | Specifies `pip install -r requirements.txt`, which requires network if wheels are not local. |
| Requirements | `requirements.txt` | Minimalist (2 pkgs) | Lists only `rapidfuzz>=3.9,<4` and `indic-transliteration>=2.3,<3`. Does not include PyMuPDF, OpenPyXL, etc. |
| Backend Manifest | `backend/pyproject.toml` | Comprehensive | Full dependencies for FastAPI, DB, OCR, TrOCR, benchmarks. |
| API Server | `backend/medshield/api/app.py` | Functional (when deps met) | Exposes REST API with CSRF, cookie JWT auth, and RBAC. |
| Frontend Manifest | `frontend/package.json` | Uninstalled | Dependencies not installed; `node_modules` absent. |

---

## 3. High-Level Findings by Specialist Role

### 3.1 Senior Full-Stack Architect
- **Architectural Divergence:** The repository maintains two parallel pipelines: the web console pipeline (`backend/medshield/pipeline.py`) which parses text, CSV, XLSX, JSON, FHIR, HL7, and PDFs; and the competition adapter (`backend/medshield/competition.py`) which re-implements a simplified, highly defensive loop that refuses to parse FHIR, rejects rich JSON, and only links CSV files.
- **Reusability Failure:** The competition CLI fails to leverage the robust `formats/structured.py` parser that already handles FHIR R4 and nested JSON hierarchies.

### 3.2 Senior Backend Engineer
- **Database & Concurrency:** In `backend/medshield/storage/db.py`, the SQLite driver uses `BEGIN IMMEDIATE` to prevent multi-writer concurrency deadlocks, but in-process concurrency under heavy file ingestion can lead to SQLite lock timeouts if transactions remain open during parsing.
- **Session Revocation:** Local JWT sessions are stateless. A revoked session or logged-out token is tracked via `revoked_sessions` table, but token decode requires DB query to check revocation; if skipped, replay occurs.

### 3.3 Senior Frontend Engineer
- **Unmet Build Dependencies:** The `frontend` directory lacks `node_modules` entirely, preventing local static build or runtime execution without running `npm install`.
- **Mock vs. Live Data:** While `LiveAnalysis.tsx` and `DocumentDetail.tsx` connect to `/api/documents` and `/api/analyze`, several views (`Benchmark.tsx`) read static bundled JSON fixtures rather than live benchmarking endpoints.

### 3.4 Senior Cybersecurity Engineer & Penetration Tester
- **Sandbox Fail-Closed Behavior:** In `backend/medshield/verify/verifier.py`, missing external binaries (e.g. Tesseract) results in `Outcome.INCOMPLETE`.
- **Sensitive Log Scrubbing:** `backend/medshield/security/logscrub.py` uses heuristic pattern matching to redact logs. While truncation prevents catastrophic backtracking, raw stack traces containing unparsed input fragments could potentially leak identifiers.
- **Crypto-Shredding & Keys:** `crypto.py` correctly uses AES-256-GCM with per-document DEKs wrapped by tenant KEKs via HKDF-SHA256.

### 3.5 Privacy Engineer
- **Date Shifting Limitations:** Dates are shifted using a per-patient offset derived from `patient_key`. In `protect/transform.py`, `patient_key` falls back to `mrn:` or `name:`. If the same patient visits two hospitals with different MRNs and their name is not extracted into `f.canonical`, the records receive different date offsets, breaking longitudinal alignment.
- **Age Banding & Quasi-Identifiers:** Ages are banded into 5-year intervals (`40-44`), and 90+ is capped. Quasi-identifier risk is summarized using $k$-anonymity and $l$-diversity metrics in `core/privacy_risk.py`.

### 3.6 Healthcare Data Specialist
- **Clinical Term Preservation:** `clinical_terms.txt` successfully safeguards eponymous conditions (`Parkinson's`, `Alzheimer's`, `Crohn's`, `Bell's palsy`), medications (`Ramipril`, `Metformin`, `Dolo 650`), and clinical abbreviations (`BP 150/90`, `1-0-1`).
- **FHIR R4 Incompatibility in Competition CLI:** The competition CLI deliberately quarantines FHIR R4 documents, destroying all clinical utility for FHIR inputs during judged evaluation.

---

## 4. Final Verdict

| Dimension | Assessment |
|---|---|
| **Runnable State** | **BLOCKED** (Missing Python dependencies on host; missing `node_modules` in frontend) |
| **Hackathon Compliance** | **PARTIAL / FAILING ON MANDATORY FORMATS** (Quarantines FHIR R4 and complex JSON) |
| **Security Posture** | **STRONG DEFENSIVE DESIGN** (Envelope encryption, RLS, audit hash chains, fail-closed verifier) |
| **Recommended Action** | Implement immediate P0 fixes for CLI imports, bundle wheels offline, restore FHIR parsing via `structured.py`, and generalize cross-hospital linkage. |

**OVERALL VERDICT: NOT READY (SUBMISSION BLOCKER PRESENT)**
