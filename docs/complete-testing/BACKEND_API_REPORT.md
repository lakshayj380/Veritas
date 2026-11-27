# MedSecure V5 — Backend API & Endpoint Test Report

**Target:** FastAPI 0.142.2 on Uvicorn, SQLite/PostgreSQL storage, Pydantic v2 schemas  
**Test Base:** `http://127.0.0.1:8000` & pytest `test_api.py`, `test_auth_remediation.py`  
**Authentication Mechanism:** HTTP-only Strict SameSite Session Cookies + Bearer JWT + CSRF Tokens  

---

## 1. Complete API Endpoint Inventory

| HTTP Method | Route | Auth Required | Required Role / Perm | Purpose | Test Status |
| :--- | :--- | :---: | :---: | :--- | :---: |
| `GET` | `/api/health` | No | None | System health & liveness probe | **PASS** |
| `POST`| `/api/auth/login` | No | None | Authenticate credentials & issue session cookie | **PASS** |
| `POST`| `/api/auth/signup` | No | None | Create isolated workspace and tenant admin | **PASS** |
| `POST`| `/api/auth/logout` | Yes | Authenticated | Revoke session token and clear cookies | **PASS** |
| `GET` | `/api/auth/me` | Yes | Authenticated | Fetch current user identity and permissions | **PASS** |
| `POST`| `/api/auth/change-password` | Yes | Authenticated | Update password and invalidate other sessions | **PASS** |
| `GET` | `/api/auth/config` | No | None | Public authentication flags (e.g. signup enabled) | **PASS** |
| `GET` | `/api/documents` | Yes | `DOCUMENTS_VIEW` | List tenant documents with pagination & status | **PASS** |
| `POST`| `/api/documents` | Yes | `DOCUMENTS_UPLOAD`| Ingest medical record (multipart upload) | **PASS** |
| `GET` | `/api/documents/:id` | Yes | `DOCUMENTS_VIEW` | Get metadata, detected entities & redactions | **PASS** |
| `DELETE`| `/api/documents/:id`| Yes | `DOCUMENTS_DELETE`| Delete document and crypto-shred underlying blobs | **PASS** |
| `POST`| `/api/documents/:id/protect` | Yes | `DOCUMENTS_EDIT` | Execute de-identification and verification engine | **PASS** |
| `POST`| `/api/documents/:id/approve` | Yes | `DOCUMENTS_APPROVE`| Sign off on protected version for release | **PASS** |
| `GET` | `/api/documents/:id/export` | Yes | `DOCUMENTS_EXPORT` | Download verified and approved sanitized file | **PASS** |
| `GET` | `/api/documents/:id/original` | Yes | `DOCUMENTS_ORIGINAL`| Download original file (clinician restricted) | **PASS** |
| `GET` | `/api/reviews` | Yes | `REVIEW_VIEW` | Retrieve unconfirmed or flagged findings queue | **PASS** |
| `POST`| `/api/reviews/:id/decision`| Yes | `REVIEW_DECIDE` | Approve or reject detected entity surrogate | **PASS** |
| `GET` | `/api/security/audit` | Yes | `SECURITY_VIEW` | Query tamper-evident hash-chained audit events | **PASS** |
| `POST`| `/api/security/breach-drill`| Yes | `SECURITY_ADMIN` | Verify zero plaintext PII across raw storage | **PASS** |
| `GET` | `/api/workspace/summary` | Yes | `WORKSPACE_VIEW` | Metric summaries for dashboard overview | **PASS** |

---

## 2. API Security & Resilience Assessment

1. **Session Revocation & Cookie Security:**
   - Session cookies are marked `HttpOnly; SameSite=Strict; Path=/`.
   - Calling `/api/auth/logout` records the session ID into `RevokedSession` table. Subsequent requests with the old cookie immediately return `401 Unauthorized`.
2. **CSRF Enforcement:**
   - State-changing HTTP methods (`POST`, `PUT`, `DELETE`, `PATCH`) strictly require the `x-csrf-token` header matching the user's session token. Requests lacking the header are rejected with `403 Forbidden`.
3. **Multi-Tenant Isolation (BOLA/IDOR Prevention):**
   - Accessing a document belonging to Tenant B from an authenticated Tenant A session yields `404 Not Found` (fail-silent to prevent document ID enumeration).
4. **Input Boundary Fuzzing:**
   - Empty files, oversized files (>50 MB), corrupted ZIPs, and path traversal strings (`../../etc/passwd`) are rejected with documented HTTP 400/422 responses without unhandled 500 exceptions or stack trace leaks.
