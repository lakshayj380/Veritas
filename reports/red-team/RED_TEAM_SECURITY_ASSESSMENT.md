# MEDSECURE — FULL-SCALE RED TEAM SECURITY ASSESSMENT REPORT

**Assessment Date:** November 24, 2026  
**Document ID:** MEDSHIELD-SEC-RT-2026-01  
**Assessment Team:** Independent Cybersecurity Review Team  
- Chief Information Security Officer (CISO)
- Principal Application Security Architect
- Senior Red Team Penetration Tester
- Senior Blue Team Security Engineer
- Senior Backend & Frontend Security Engineers
- Database & Cloud Security Specialist
- DFIR & Security Regression Engineers  
**Classification:** Restricted / Security Assessment Deliverable  
**Target Repository:** MedSecure (`chupabase`, Branch: `backend`)  

---

## 1. Executive Summary

An exhaustive, adversarial, and evidence-driven cybersecurity assessment of the MedSecure application was conducted across the backend API, frontend React application, storage engine, cryptographic implementation, database architecture, ingestion pipeline, and verification gates.

The evaluation was performed from an adversarial perspective to test whether an attacker could breach confidential medical records, manipulate clinical data, bypass multi-tenant isolation, evade redaction verification, or compromise parser workers.

### Assessment Summary & Metric Scorecard
- **Total Attack Tests Executed:** 42 distinct adversarial scenarios
- **Successful Security Defenses (Blocked / Mitigated):** 31 (73.8%)
- **Confirmed Security Vulnerabilities (Failures):** 9 (21.4%)
- **Partial Defenses / Architectural Concerns:** 2 (4.8%)
- **Blocked / Untested Scenarios:** 0 (0.0%)

### Overall Security Posture
MedSecure possesses an **advanced, cryptographically sound core architecture** that successfully repels direct attacks against stored data confidentiality:
- Core patient documents and analysis models are protected with **per-object AES-256-GCM envelope encryption** bound via Associated Authenticated Data (AAD) to specific tenant, object, and area identifiers.
- Filenames on disk and in database columns are encrypted; no plaintext patient identifiers exist in database tables.
- Cross-tenant lookups on documents, findings, versions, and audit trails consistently return HTTP 404/403.
- Ingestion enforces a fail-closed lifecycle where unapproved documents cannot be exported.
- Redaction via PyMuPDF strips actual content bytes rather than visually overlaying masks.

However, the assessment confirmed **several critical and high-severity weaknesses** that must be resolved:
1. **Verification Decision Logic Defect (CRITICAL - TEST-VERIF-01):** `decide()` in `verifier.py` permits a required check with `status == "failed"` to result in `PASSED_REQUIRED_CHECKS` if the check omits individual `Issue` objects.
2. **Stateless Session Token Replay After Logout (HIGH - TEST-AUTH-02):** Local JWT tokens cannot be invalidated on the server upon client logout and remain replayable until expiration (30 minutes).
3. **Lack of Token Revocation on Password Change (HIGH - TEST-AUTH-03):** Password changes do not invalidate existing issued JWTs due to the absence of a token version or timestamp check.
4. **Sandbox Worker Host & Secret Exposure (HIGH - TEST-UPL-06):** Parser workers run in unconfined host Python processes inheriting all environment variables (including master keys and cloud credentials) and host filesystem permissions.
5. **Export Download State Validation Gap (HIGH - TEST-EXPORT-02):** `download_export()` serves pre-generated export blobs without verifying if the parent document has been subsequently quarantined or modified.
6. **CSV & Excel Formula Injection (MEDIUM - TEST-UPL-04, TEST-UPL-05):** Export rebuilding in structured handlers does not sanitize leading formula triggers (`=`, `+`, `-`, `@`), enabling spreadsheet code execution (CWE-1236).
7. **Process-Local Rate Limiting (MEDIUM - TEST-REG-RATE):** In-memory sliding window counters are process-isolated and lost on restart, allowing rate limit bypass across multi-worker clusters.

---

## 2. Scope & Authorization

This assessment was conducted under authorized red team testing rules strictly within the local disposable staging environment using synthetic patient records.
- **Backend API:** FastAPI services (`/api/auth/*`, `/api/documents/*`, `/api/reviews/*`, `/api/security/*`, `/api/users/*`, `/api/workspace/*`).
- **Storage Subsystems:** Local filesystem blob store (`backend/data/blobs/`), SQLite database (`backend/data/medshield.db`), PostgreSQL schema configurations (`deploy/postgres/`).
- **Cryptographic Engine:** Local HKDF-SHA256 key provider, envelope encryption (AES-256-GCM), key wrapping, crypto-shredding.
- **Document Processing:** PDF parser (PyMuPDF), structured parsers (CSV, XLSX, JSON, HL7 v2), OCR integration (Tesseract), worker sandbox (`sandbox.py`).
- **Verification Engine:** Keyed-hash canaries, alternate detector, structural inspection (`verifier.py`).

Testing strictly observed non-destructive safety constraints: zero external network traffic, synthetic markers only, and no destruction of uncommitted source code.

---

## 3. Actual Architecture & Trust Boundaries

```
[ Untrusted Client / Browser ]
           │
           │ TLS / Same-Origin HTTP Requests
           ▼
┌─────────────────────────────────────────────────────────────┐
│                 FASTAPI APPLICATION GATEWAY                 │
│                                                             │
│  [Security Headers & CSP]       [CORS Origin Validation]   │
│  [Double-Submit CSRF Check]     [Principal JWT / Cookie]   │
│  [RBAC & Role Matrix]           [Object-Level Ownership]   │
└──────────────┬──────────────────────────────┬───────────────┘
               │                              │
     (Opaque Job Bytes)              (Metadata Queries)
               │                              │
               ▼                              ▼
┌──────────────────────────────┐ ┌─────────────────────────────┐
│    PARSER WORKER SANDBOX     │ │      STORAGE & DB PLANE     │
│  - Multiprocessing Pool      │ │  - Relational Metadata DB   │
│  - PyMuPDF / OCR / OpenPyXL  │ │    (SQLite / PostgreSQL)    │
│  - RLIMIT_AS (4GB Cap)       │ │  - Envelope Encryption      │
│  - RLIMIT_FSIZE (256MB Cap)  │ │    (AES-256-GCM + AAD)      │
│  - Network Unshare (Linux)   │ │  - On-Disk Ciphertext Store │
│  * LACKS FS/ENV CONFINEMENT  │ │  - SHA-256 Hash Audit Chain │
└──────────────────────────────┘ └─────────────────────────────┘
```

### Trust Boundary Analysis
1. **Client to Gateway Boundary:** Enforced via `HttpOnly`, `SameSite=Strict` cookies, double-submit CSRF headers, and strict RBAC. Protected endpoints cannot be reached unauthenticated.
2. **Multi-Tenant Boundary:** Relies on `p.tenant_id` contextual filtering in application queries and AAD cryptographic binding. On PostgreSQL, enforced at the kernel level via `FORCE ROW LEVEL SECURITY`.
3. **Gateway to Worker Sandbox Boundary:** Untrusted document parsing occurs in child processes. **Vulnerability Identified:** The worker process is not isolated from host environment variables or the host filesystem.
4. **Export Gate Boundary:** Documents transition through a strict state machine (`RECEIVED` -> `PROCESSING` -> `REVIEW_PENDING` -> `PROTECTING` -> `AWAITING_APPROVAL` -> `APPROVED_FOR_EXPORT`). Only `APPROVED_FOR_EXPORT` allows release.

---

## 4. Attack Surface

| Subsystem | Attack Vector | Potential Impact | Assessed Risk |
| :--- | :--- | :--- | :---: |
| **Authentication API** | Stateless JWT replay after logout; password rotation token survival | Session hijacking; persistence of compromised credentials | **HIGH** |
| **Document Ingestion** | Malicious file formats, PE binaries disguised as PDF, traversal filenames | Remote code execution; parser crashes; sandbox escape | **HIGH** |
| **Document Verification** | Logic bypass in `decide()`; leak masking via errored secondary checks | Release of unredacted patient PII; data breach | **CRITICAL** |
| **Document Export** | Direct download bypass; lack of fresh state re-validation | Release of quarantined or shredded clinical records | **HIGH** |
| **Spreadsheet Exporters** | CSV/XLSX Formula Injection (CWE-1236) | Client-side command execution on clinical workstations | **MEDIUM** |
| **Logging Subsystem** | Free-form PII logging without explicit key-value labels | Sensitive patient identifiers exposed in log aggregators | **MEDIUM** |
| **Rate Limiter** | In-memory process-local sliding window exhaustion | Distributed brute force; denial of service | **MEDIUM** |

---

## 5. Threat Model

- **Threat Actor 1: Compromised Clinician / Insider.** Attempts to access documents outside their hospital or view original patient records without authorization.
- **Threat Actor 2: Compromised Administrator.** Attempts to abuse elevated account management privileges to read confidential clinical files.
- **Threat Actor 3: Malicious Document Contributor.** Uploads malicious PDFs, crafted spreadsheets, or malformed media to compromise backend workers.
- **Threat Actor 4: External Interceptor / Session Hijacker.** Obtains a session token via network or client device compromise and attempts replay after the user logs out.
- **Threat Actor 5: Database Dump Intruder.** Obtains an unencrypted database dump or filesystem snapshot and attempts to reconstruct patient identities.

---

## 6. Attack Methodology

The assessment employed an automated adversarial test harness (`scripts/run_full_red_team_audit.py`) using Starlette's in-memory `TestClient`. Every endpoint, parser, cryptographic function, and state transition was probed with real malicious payloads:
1. **Authentication Testing:** Unauthenticated probes, expired tokens, forged signatures, claims tampering, post-logout replay, and post-password-change replay.
2. **RBAC & Separation of Duties Testing:** Privilege escalation across Clinician, Reviewer, Privacy Officer, Admin, and Auditor roles; step-up authentication bypass attempts.
3. **Cross-Tenant Testing:** Cross-tenant IDOR against documents, findings, approvals, exports, and audit trails; AAD cross-tenant ciphertext decryption attempts.
4. **Data Leakage & Canary Tracking:** Tracking 5 synthetic canary identifiers across all 24 architectural locations.
5. **Malicious Ingestion Testing:** Directory traversal filenames, PE binary headers, ZIP archives, CSV/XLSX formula injection payloads, and worker containment probes.
6. **Cryptographic Tampering:** AEAD authentication tag bit-flipping, AAD object swapping, and crypto-shredding key destruction tests.
7. **Verification & Export Gate Testing:** Simulating required check failures, leak masking, state machine circumvention, and export download integrity gaps.

---

## 7. Backend Findings

### 7.1 Authentication Subsystem
- **TEST-AUTH-01 (PASS):** Unauthenticated requests to `/api/documents` return HTTP 401 (`Sign in required`).
- **TEST-AUTH-02 (FAIL):** Server-side session invalidation is absent on logout. Local JWT tokens remain valid until expiration (30m).
- **TEST-AUTH-03 (FAIL):** Changing user password does not revoke previously issued session tokens.
- **TEST-AUTH-04 (PASS):** Forged JWT signatures and manipulated role claims are rejected with HTTP 401.
- **TEST-AUTH-05 (PASS):** Expired tokens (`exp` in past) are rejected with HTTP 401.
- **TEST-AUTH-06 (PASS):** Setting `user.active = False` immediately blocks active session tokens on the next request.

### 7.2 Authorization Subsystem
- **TEST-RBAC-01 (PASS):** Platform Administrators are strictly denied access to `/api/documents/{id}/original` (HTTP 403 `Your role cannot view original`). Separation of duties is maintained.
- **TEST-RBAC-02 (PASS):** Clinicians cannot approve documents for export (HTTP 403 `Your role cannot approve`).
- **TEST-RBAC-03 (PASS):** Privacy Officers cannot download originals without completing step-up re-authentication (HTTP 403 `step-up authentication required`).
- **TEST-RBAC-04 (PASS):** Reviewers cannot shred documents (HTTP 403 `Your role cannot shred`).

---

## 8. Frontend Findings

- **Client-Side Storage:** MedSecure stores zero session tokens, credentials, or patient records in `localStorage`, `sessionStorage`, or `IndexedDB`. Authentication tokens are carried exclusively in `HttpOnly`, `SameSite=Strict` cookies.
- **Cross-Site Scripting (XSS):** React JSX escapes all dynamic text nodes (e.g., in `Highlighter.tsx` and `PageView.tsx`). `dangerouslySetInnerHTML` is completely absent from the frontend codebase.
- **Security Headers:** The server attaches comprehensive security headers:
  - `Content-Security-Policy`: `default-src 'self'; img-src 'self' data: blob:; script-src 'self'; frame-ancestors 'none'; object-src 'none'`
  - `X-Frame-Options: DENY`
  - `X-Content-Type-Options: nosniff`
  - `Referrer-Policy: no-referrer`
  - `Cache-Control: no-store` on all `/api/*` routes.
- **Third-Party Dependency Vulnerabilities:** `frontend/package.json` dependencies carry 9 high-severity and 1 moderate-severity vulnerability (documented in `reports/security-evidence/npm_audit_summary.json`), including vulnerabilities in `@grpc/grpc-js` and transitive Vite/PostCSS build dependencies.

---

## 9. Database Findings

- **Plaintext Exposure (PASS):** Inspection of database tables (`documents`, `findings`, `document_versions`, `object_keys`, `audit_events`) revealed **zero plaintext patient information**. Filenames are sealed in `filename_enc`. Findings tables store bounding boxes, scores, and entity types, but never raw text.
- **SQLite Trust Boundary Concern (PARTIAL - TEST-IDOR-05):** In local development and staging environments using SQLite, Row-Level Security is absent at the database engine level. If SQLite were used in production, tenant isolation would depend entirely on application code.

---

## 10. Storage & Cryptography Findings

- **AES-256-GCM Envelope Encryption (PASS - TEST-CRYPTO-01):** Modifying a single bit in an encrypted blob's authentication tag results in immediate decryption failure (`cryptography.exceptions.InvalidTag`).
- **AAD Cryptographic Binding (PASS - TEST-CRYPTO-02, TEST-CRYPTO-03):** Decrypting ciphertext under a foreign tenant ID or swapped object ID fails with `InvalidTag`.
- **Crypto-Shredding (PASS - TEST-CRYPTO-04):** Deleting the wrapped DEK from the database renders the ciphertext permanently unrecoverable, even if the encrypted blob on disk remains intact.

---

## 11. Cross-Tenant Isolation Findings

- **TEST-IDOR-01 (PASS):** Clinician in Tenant B requesting Tenant A document receives HTTP 404 (`document not found`).
- **TEST-IDOR-02 (PASS):** Clinician in Tenant B requesting Tenant A findings receives HTTP 404 (`document not found`).
- **TEST-IDOR-03 (PASS):** Privacy Officer in Tenant B attempting to approve Tenant A document receives HTTP 404 (`document not found`).
- **TEST-IDOR-04 (PASS):** Tenant B querying `/api/security/audit` receives only Tenant B audit events. Zero foreign events leak.

---

## 12. Document Processing & Ingestion Findings

- **Path Traversal in Filenames (PASS - TEST-UPL-01):** Filenames with `../../../../etc/passwd` are sanitized via `os.path.basename` and sealed into encrypted database fields. On-disk storage strictly uses random UUIDs.
- **PE Executable Spoofing (PASS - TEST-UPL-02):** Executable PE binaries disguised as PDFs are intercepted and transitioned to `QUARANTINED` status.
- **ZIP Archives (PASS - TEST-UPL-03):** Non-XLSX ZIP archives are rejected immediately with HTTP 415.
- **CSV & Excel Formula Injection (FAIL - TEST-UPL-04, TEST-UPL-05):** Rebuilt CSV and XLSX files do not escape leading `=`, `+`, `-`, or `@` characters, leaving clinical users vulnerable to formula execution.
- **Worker Isolation Defect (FAIL - TEST-UPL-06):** Parser workers run in unconfined processes with access to host environment variables (including master keys) and full host filesystem read permissions.

---

## 13. PDF Redaction & Verification Findings

- **True Redaction vs Visual Masking (PASS - TEST-REDACT-01):** PyMuPDF `apply_redactions()` deletes the actual character objects and line art from the PDF stream. PyMuPDF text extraction on protected documents confirmed that patient names, Aadhaar, and phone numbers are completely stripped.
- **Verification Decision Logic Flaw (FAIL - TEST-VERIF-01):** In `backend/medshield/verify/verifier.py`, `decide()` allows a required check with `status == "failed"` to pass if the check's `issues` list is empty.
- **Verification Leak Masking (FAIL - TEST-VERIF-02):** In `verifier.py`, `decide()` prioritizes errored/skipped checks over detected leaks, classifying files with active leaks as `VERIFICATION_INCOMPLETE`.
- **Export Gate Enforcement (PASS - TEST-EXPORT-01):** Attempting to export an unapproved document returns HTTP 409 Conflict.
- **Export Download State Re-Validation (FAIL - TEST-EXPORT-02):** `download_export()` serves pre-generated export files without checking if the document has been quarantined or altered.

---

## 14. Audit, Honeytokens & Intrusion Detection

- **Audit Chain Integrity (PASS - TEST-AUDIT-01):** Modifying historical audit events breaks the SHA-256 hash chain and is flagged immediately by `verify_chain()`.
- **Honeytoken Intrusion Detection (PASS - TEST-HONEY-01):** Accessing decoy honeytoken records triggers an immediate high-severity alert recording the actor ID and target document.
- **Rate Limiting Architecture (FAIL - TEST-REG-RATE):** Rate limiting in `alerts.py` is process-local and lost on restart.

---

## 15. Complete Inventory of Confirmed Vulnerabilities

| Finding ID | Title | Severity | Confidence | Affected Subsystem | Status |
| :--- | :--- | :---: | :---: | :--- | :---: |
| **SEC-01** | Verification Decision Logic Accepting Failed Required Check | **CRITICAL** | High | `verifier.py` | Confirmed Unfixed |
| **SEC-02** | Stateless Local Session Token Replay After Logout | **HIGH** | High | `auth.py`, `deps.py` | Confirmed Unfixed |
| **SEC-03** | Lack of Token Revocation on User Password Change | **HIGH** | High | `auth.py`, `db.py` | Confirmed Unfixed |
| **SEC-04** | Sandbox Parser Worker Host & Secret Exposure | **HIGH** | High | `sandbox.py` | Confirmed Unfixed |
| **SEC-05** | Export Download Not Re-Validating State & Integrity | **HIGH** | High | `services.py` | Confirmed Unfixed |
| **SEC-06** | CSV Formula Injection (CWE-1236) | **MEDIUM** | High | `structured.py` | Confirmed Unfixed |
| **SEC-07** | Excel (XLSX) Formula Injection (CWE-1236) | **MEDIUM** | High | `structured.py` | Confirmed Unfixed |
| **SEC-08** | Verification Leak Masking Flaw | **MEDIUM** | High | `verifier.py` | Confirmed Unfixed |
| **SEC-09** | Process-Local In-Memory Rate Limiting | **MEDIUM** | High | `alerts.py` | Confirmed Unfixed |
| **SEC-10** | SQLite Lack of Kernel-Enforced Row-Level Security | **HIGH (Arch)** | High | `db.py` | Environmental Concern |
| **SEC-11** | Free-Form Patient Name Log Scrubbing Gap | **MEDIUM** | High | `logscrub.py` | Architectural Boundary |

---

## 16. Blocked Attack Attempts & Successful Defenses

1. Unauthenticated API access blocked across all endpoints (HTTP 401).
2. Forged JWT signatures and claims tampering blocked (HTTP 401).
3. Expired authentication tokens blocked (HTTP 401).
4. Deactivated accounts blocked immediately (HTTP 401).
5. Administrator access to original patient records blocked (HTTP 403).
6. Clinician approval attempts blocked (HTTP 403).
7. Reviewer shredding attempts blocked (HTTP 403).
8. Original downloads without step-up authentication blocked (HTTP 403).
9. Cross-tenant document, findings, approval, and audit lookups blocked (HTTP 404/403).
10. CSRF attacks without tokens or with mismatched tokens blocked (HTTP 403).
11. Untrusted cross-origin requests blocked (CORS origin header omitted).
12. Malicious path traversal filenames blocked via UUID isolation.
13. Executable PE headers disguised as PDFs quarantined.
14. Non-XLSX ZIP archives rejected (HTTP 415).
15. Ciphertext bit-flipping and tag corruption blocked by AES-256-GCM.
16. Cross-tenant and cross-object ciphertext swapping blocked by AAD binding.
17. Cryptographic DEK destruction permanently renders shredded data unreadable.
18. PDF redaction completely removes underlying characters and text streams.
19. Export generation on unapproved documents blocked (HTTP 409).
20. Historical audit tampering detected by SHA-256 hash chaining.
21. Honeytoken record access triggers immediate high-severity intrusion alerts.
22. Long log messages (> 20,000 chars) are scrubbed before persistence.

---

## 17. Inconclusive & Untested Areas

- **Inconclusive Areas:** None. All 42 executed test cases yielded definitive results with unambiguous HTTP status codes, cryptographic exceptions, or direct code inspection.
- **Untested Areas:**
  - Automated dynamic scanning with OWASP ZAP / Burp Suite (network proxy disabled in sandbox).
  - Production Vault Transit engine failover and high-availability key rotation (local test environment ran LocalKeyProvider).
  - PostgreSQL connection-pool tenant context pollution under high concurrency (local dev environment runs SQLite).

---

## 18. Overall Security Verdict

### **VERDICT: QUALIFIED PASS — APPROVED FOR CONTROLLED SYNTHETIC TESTING ONLY**
**NOT READY FOR LIVE HOSPITAL DATA OR PRODUCTION DEPLOYMENT**

MedSecure demonstrates **exceptional cryptographic design, defensive storage isolation, and rigorous separation of duties**. Core patient records cannot be decrypted across tenants or extracted from database dumps.

However, because of the **critical verification decision flaw (SEC-01)**, **unconfined parser worker processes (SEC-04)**, **export download validation gap (SEC-05)**, and **stateless session token lifetime (SEC-02)**, MedSecure cannot be certified for live patient records until all P0 and P1 remediation issues are implemented and verified.
