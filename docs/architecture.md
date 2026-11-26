# Architecture

MedSecure is a **modular monolith**: one FastAPI service, one isolated parser worker, one database, one encrypted object store and one React console. It is deliberately not microservices. Trust boundaries are drawn where the risk is (untrusted parsing, key material, audit evidence), not around every feature.

## Components

```mermaid
flowchart TB
  subgraph Edge
    B[Browser: React console<br/>HttpOnly session cookie + CSRF]
  end
  subgraph API["FastAPI service (non-root, read-only FS)"]
    AU[Auth: sessions, step-up, throttling]
    PE[Policy enforcement: RBAC + per-document checks]
    SM[Document state machine]
    AD[Audit chain + alerts]
    LS[Log scrubber]
  end
  subgraph Worker["Parser sandbox (separate process)"]
    PA[Parsers: PDF · OCR · images · XLSX · JSON · HL7]
    DE[Detection engine]
    PR[Protect + verify]
  end
  subgraph Data["Data plane (internal network)"]
    PG[(PostgreSQL<br/>RLS forced, app role NOBYPASSRLS)]
    OS[(Encrypted object store<br/>ciphertext only)]
    KM[Key provider<br/>local HKDF or Vault Transit]
  end
  B -- HTTPS --> AU --> PE --> SM
  SM -- bytes in, results out<br/>no DB handle, no keys --> Worker
  SM --> PG
  SM --> OS
  SM --> KM
  SM --> AD --> PG
```

| Boundary | Why it exists | How it is enforced |
|---|---|---|
| Parser sandbox | PDFs, images, spreadsheets and OCR are attack surface | Separate process with a timeout and best-effort resource limits and Linux network namespace. Isolation setup failures do not currently block processing, and spawned workers inherit environment variables that can contain credentials. Network, filesystem and secret isolation must not be assumed; production use is blocked pending a fail-closed isolated worker and representative tests. |
| Keys vs data | A stolen disk or database must reveal nothing | Ciphertext on disk; data keys wrapped by tenant keys and stored in the database; tenant keys derived from a master key held outside the database, or kept inside Vault. |
| Tenant isolation | One hospital must never see another's rows | PostgreSQL row-level security, `FORCE`d, keyed on `app.tenant_id` per transaction; the app role cannot bypass it. Application code also filters by tenant. |
| Audit evidence | Administrators must not silently rewrite history | Append-only hash chain per tenant, verifiable on demand; details scrubbed before writing. |

## Document state machine

```mermaid
stateDiagram-v2
  [*] --> RECEIVED: upload (encrypted V0)
  RECEIVED --> PROCESSING
  PROCESSING --> QUARANTINED: unsupported / malformed / timeout
  PROCESSING --> REVIEW_PENDING: uncertain detections
  PROCESSING --> PROTECTING: all confident
  REVIEW_PENDING --> PROTECTING: reviewer decided every item
  PROTECTING --> AWAITING_APPROVAL: PASSED_REQUIRED_CHECKS
  PROTECTING --> HITL_PENDING: review flags, or leak after 2 auto-fixes
  PROTECTING --> VERIFICATION_INCOMPLETE: a required check could not run
  HITL_PENDING --> PROTECTING: reviewer redacts flagged regions (new version)
  HITL_PENDING --> AWAITING_APPROVAL: review-level flags dismissed with justification
  AWAITING_APPROVAL --> APPROVED_FOR_EXPORT: privacy officer (second person when required)
  APPROVED_FOR_EXPORT --> APPROVED_FOR_EXPORT: export (hash re-checked, fingerprinted, expiring link)
  RECEIVED --> DELETED: live keys and rows removed (optional step-up)
  AWAITING_APPROVAL --> DELETED
  APPROVED_FOR_EXPORT --> DELETED
```

Rules that never bend:

- Only `APPROVED_FOR_EXPORT` can produce a download, and only if the stored bytes still hash to the approved SHA-256.
- `VERIFICATION_INCOMPLETE` is never a pass. A reviewer cannot dismiss it, and cannot dismiss a confirmed leak.
- Every correction (automatic or human) creates a new immutable version linked to its parent.
- Automatic remediation is bounded (2 attempts) so a loop always ends with a human.

## Data model

No column holds patient text. Values exist only inside encrypted objects.

| Table | Holds |
|---|---|
| `tenants`, `users` | Accounts, roles, scrypt hashes, workspace approval/access controls and cancellable sample-job state |
| `documents` | State, policy, purpose, owner, reviewer, **encrypted filename**, counts (no values) |
| `object_keys` | Wrapped data key + key version per stored object; deleting a row crypto-shreds its object |
| `document_versions` | Version number, role, parent, SHA-256, verification report (types and locations only) |
| `findings` | Entity type, score, route, review decision, offsets / page boxes, evidence, never the value |
| `approvals` | Approver, version, SHA-256 |
| `exports` | Recipient, purpose, expiry, and the *fake* tokens used for leak tracing |
| `audit_events` | Hash-chained events with scrubbed details |
| `security_alerts` | Honeytoken hits, rate anomalies, integrity mismatches |

Object areas (`originals`, `analysis`, `candidates`, `exports`, `meta`) are logically separate; paths contain only opaque ids.

## Request flow: upload to export

1. **Upload:** size cap, then content sniffing (magic bytes beat extensions: a `.pdf` that is not a PDF is rejected). The original is sealed with a fresh data key, and the filename is sealed too.
2. **Analyse (sandbox):** parse to *segments* (a CSV cell, a FHIR path, an HL7 field, a page of OCR words), then run the detection engine per record so names propagate within a patient's record.
3. **Review (if needed):** the assigned reviewer sees the original with highlights or page boxes, confirms or rejects, and can add spans or regions.
4. **Protect + verify (sandbox):** apply the purpose policy, then re-open the saved output and run every required check, auto-fixing confirmed leaks at most twice.
5. **Approve:** a privacy officer who did not upload the document approves a specific version hash.
6. **Export:** the hash is re-checked; Research exports are re-generated with recipient-specific surrogates and re-verified; the link expires in 10 minutes.

## Technology

| Layer | Choice |
|---|---|
| API | Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2 |
| Detection | Own engine + rapidfuzz, indic-transliteration, optional spaCy `en_core_web_sm` |
| Documents | PyMuPDF (true redaction + scrub), Tesseract (eng + hin), OpenCV (QR, faces), openpyxl |
| Crypto | `cryptography` AES-GCM and HKDF; optional HashiCorp Vault Transit |
| Storage | PostgreSQL 16 with RLS (SQLite for local development) |
| Console | React 18, TypeScript, Tailwind, Vite |
| Ops | Docker (hardened), docker compose, GitHub Actions (tests incl. PostgreSQL RLS, console build, image smoke test) |

Workspace sample jobs reserve a persisted generation token before starting. Creation/removal and document write stages serialize with SQLite `BEGIN IMMEDIATE` or a PostgreSQL workspace row lock. Workers re-check existence after expensive processing, so deletion cannot recreate document rows or blobs. Parsing and verification run outside those transactions. Sample jobs run in the API process; a cancelled or interrupted load can be cleared and retried from Settings.
