# MedSecure V5 — Database & Persistence Security Report

**ORM & Migration Tool:** SQLAlchemy 2.0 + Alembic  
**Supported Storage Profiles:**
1. `local_offline`: Zero-dependency SQLite file database (default for offline CLI and local development)
2. `cloud_postgres` / `neon`: Managed PostgreSQL with connection pooling and SSL

---

## 1. Data Schema & Integrity Controls

The database schema (`backend/medshield/storage/db.py`) defines 8 primary entities:
- `Tenant`: Multi-tenant boundary and workspace properties.
- `User`: Account identities, Argon2 password hashes, role assignments.
- `RevokedSession`: Blacklisted JWT session tokens with revocation timestamps.
- `Document`: Ingested medical record metadata, format types, lifecycle state.
- `Version`: Content hash, verification fingerprints, and snapshot identifiers.
- `Approval`: Digital signatures, approver role, and version bindings.
- `Export`: Fingerprinted download tokens and access expiration limits.
- `AuditEvent`: Hash-chained tamper-evident event log.

---

## 2. Persistence Security & Zero-Plaintext Storage

### 2.1 Absence of Plaintext Medical PII
In `tests/security/test.py::test_db_01_plaintext_pii_absence_in_database`:
- Raw database rows were scanned across all tables after uploading synthetic medical records.
- Patient names, Aadhaar numbers, phone numbers, and clinical note texts were verified to be absent from the database in plaintext.
- Content payloads are stored in encrypted blob storage (`backend/medshield/storage/blobs.py`) using AES-256-GCM.

### 2.2 Hash-Chained Audit Trail
- Every security and lifecycle event generates an `AuditEvent` with:
  `current_hash = SHA256(prev_hash || timestamp || event_type || actor_id || payload)`
- In `tests/security/test.py::test_audit_01_hash_chain_tamper_detection`:
  Modifying a single historical audit row in the database breaks the chain verification, triggering a high-priority security alarm.

### 2.3 Transaction Safety & Rollback
`backend/tests/test_transactions_remediation.py` verified 8 scenarios:
- Nested read and write transactions.
- Exception rollbacks leaving zero orphaned version rows or blob fragments.
- Concurrent transaction thread safety.
