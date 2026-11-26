# MEDSECURE — ACTUAL SYSTEM ARCHITECTURE & TRUST BOUNDARY AUDIT
**Document Reference:** `MEDSHIELD-ARCH-RECON-2026`  
**Classification:** RESTRICTED / INDEPENDENT SECURITY AUDIT  
**Date:** November 25, 2026  
**Auditor:** Independent Cybersecurity Red Team & Architecture Assessment Team  

---

## 1. Executive Summary

This architecture document presents the **actual, operational system architecture** of MedSecure based on static code analysis, configuration inspection, and dynamic runtime verification. It deliberately distinguishes between the intended architectural blueprint and the code that is actually running.

---

## 2. Actual vs. Blueprint Architectural Comparison

| Architectural Component | Blueprint Intention | Actual Running Implementation | Security & Reliability Implications |
| :--- | :--- | :--- | :--- |
| **Primary Database** | PostgreSQL 15+ with mandatory RLS | SQLite (default dev/edge `medshield.db`) / PostgreSQL supported in schema | Development runs on SQLite without RLS; PostgreSQL RLS is implemented in schema and tested in CI. Multi-user write concurrency is constrained by SQLite single-writer locks (mitigated via thread-local re-entrancy). |
| **Key Management (KMS)** | HashiCorp Vault Transit Engine | Dual: `VaultKeyProvider` (supported) & `LocalKeyProvider` (AES-256-GCM / HKDF) | In local/staging without Vault, DEKs are derived/unwrapped via `MEDSHIELD_MASTER_KEY` environment variable. |
| **Worker / Queue Architecture** | Distributed Celery + Redis workers | In-process synchronous & `sandbox.py` subprocess execution | There is no durable distributed message broker (Redis/RabbitMQ). Long-running OCR or batch document processing executes synchronously or via ephemeral subprocesses. Failure mid-job requires client re-submission. |
| **Object Storage** | S3 / MinIO Encrypted Buckets | Local Encrypted Filesystem (`storage/` directory) | Envelope-encrypted files stored on disk using AES-256-GCM per object (`wrapped_dek` + nonce + ciphertext + AAD). No remote cloud storage dependency. |
| **PDF Rendering & Preview** | Client-side PDF.js rendering | Server-side rasterization to PNG tiles via PyMuPDF (`fitz`) | PDF text and vector graphics never reach the client browser raw; rendered as bitmap tiles, eliminating client-side PDF exploit vectors. |
| **Authentication System** | JWT with optional Firebase Admin SDK | Dual: Local HS256 JWT with server-side revocation (`RevokedSession`) & Firebase Admin SDK | Both paths converge on local `Principal` resolution and tenant scoping in `deps.py`. Revocation is enforced via database table lookup. |

---

## 3. High-Level Data Flow Diagram

```mermaid
flowchart TD
    Client["Client Browser (React / Tailwind)"] -- "HTTPS / TLS 1.3" --> API["FastAPI Application (api/app.py)"]
    
    subgraph "Trust Boundary 1: Application Layer"
        API -- "JWT / Cookie / Session Check" --> Auth["Security & Auth (security/auth.py & deps.py)"]
        Auth -- "RevokedSession Lookup" --> DB[("Database (PostgreSQL / SQLite)")]
        API -- "Tenant Scoped Service Call" --> Services["Services Layer (services.py)"]
    end
    
    subgraph "Trust Boundary 2: Document Processing Sandbox"
        Services -- "Raw Content & Policies" --> Pipeline["Pipeline (pipeline.py)"]
        Pipeline -- "Subprocess Isolation" --> Sandbox["Sandbox Process (sandbox.py)"]
        Sandbox -- "Format Detection & Magic Bytes" --> Formats["Format Parsers (PDF / Images / CSV / JSON)"]
        Formats -- "Tesseract OCR / PyMuPDF" --> OCR["OCR Engine (eng, hin)"]
        Formats -- "Tokens & Entities" --> Detection["Detection Engine (Presidio + Indian Gazetteer)"]
        Pipeline -- "Surrogate Replacement & Canaries" --> Protection["Protection Engine (protect/)"]
        Pipeline -- "3-Way Verification" --> Verifier["Verification Engine (verify/verifier.py)"]
    end
    
    subgraph "Trust Boundary 3: Cryptographic Storage"
        Services -- "Wrapped DEK & Ciphertext" --> Storage["Storage Layer (storage/blobs.py)"]
        Storage -- "Envelope Encryption (AES-256-GCM)" --> KMS["Key Provider (Local HKDF / Vault)"]
        Storage -- "Encrypted Bytes on Disk" --> Disk[("Encrypted Blobs Storage")]
    end
```

---

## 4. Trust Boundaries & Attack Surfaces

### Boundary 1: External Client to FastAPI Boundary
- **Protocols:** HTTP/JSON API requests, multipart file uploads.
- **Controls:**
  - Double-submit CSRF header (`X-CSRF-Token`).
  - Strict SameSite cookies (`ms_session`).
  - Rate limiting (in-memory sliding window).
  - Pydantic schema validation.
- **Potential Exposure:** Denial of Service via large document uploads; unauthenticated resource probing.

### Boundary 2: Tenant Isolation Boundary
- **Controls:**
  - `tenant_id` claim in JWT cryptographically validated.
  - PostgreSQL Row-Level Security (`FORCE ROW LEVEL SECURITY`).
  - Service functions require explicit `tenant_id` parameter derived from authenticated `Principal`.
- **Potential Exposure:** Cross-tenant IDOR if a database query fails to include `tenant_id` or if connection pooling fails to reset `app.current_tenant`.

### Boundary 3: Untrusted Document Parsing Boundary
- **Controls:**
  - `sandbox.py` subprocess execution.
  - Resource limits (`RLIMIT_CPU` = 30s, `RLIMIT_AS` = 512MB).
  - Outbound network socket connections disabled (`PermissionError`).
  - Environment variables stripped of master encryption keys and tokens.
- **Potential Exposure:** Native memory corruption in MuPDF C library; infinite decompression loops; complex font rendering bugs.

### Boundary 4: Cryptographic Key & Storage Boundary
- **Controls:**
  - AES-256-GCM envelope encryption.
  - Per-object Data Encryption Key (DEK).
  - AAD bound to `tenant_id`, `object_id`, and storage `area`.
- **Potential Exposure:** Local filesystem access could allow an attacker with OS-level root privileges to read `MEDSHIELD_MASTER_KEY` from `/proc` or environment.

---

## 5. Complete Inventory of Plaintext PII Locations

| Storage / State Location | Encrypted at Rest? | Plaintext PII Present? | Exposure Conditions | Retention Policy |
| :--- | :--- | :--- | :--- | :--- |
| **`storage/originals/`** | **YES** (AES-256-GCM) | No (Ciphertext) | Only decrypted in-memory during active processing or authorized clinician download | Crypto-shredded when document is deleted |
| **`storage/candidates/`** | **YES** (AES-256-GCM) | No (Synthetic Surrogates / Redacted) | Plaintext original PII removed | Maintained across document version lifecycle |
| **`storage/exports/`** | **YES** (AES-256-GCM) | No (Recipient-specific surrogates) | Plaintext original PII removed | Retained until export expiration (default 48h) |
| **Database `documents` table** | Partially (`filename_enc`) | No | Metadata only (owner, size, state, policy) | Deleted on document purge |
| **Database `audit_events` table** | Plaintext in DB | **NO** (Logscrub applied) | Identifiers scrubbed via regex and gazetteer | Hash-chained append-only |
| **Application Log Streams** | Plaintext on disk | **NO** (Logscrub applied) | Sanitized by `logscrub.py` (Devanagari & Latin regexes) | Standard system rotation |
| **Worker `/storage/tmp/`** | Ephemeral | Transient | Exists temporarily during OCR/rasterization | Wiped on process termination |
| **Client Browser Memory** | N/A | Transient PNG Tiles | Original document preview displays to authorized clinician only | Destroyed on tab close / logout |
