# Database Security, Multi-Tenancy & Audit Hash-Chaining Report

## 1. Multi-Tenant Isolation
- The backend database architecture enforces tenant-level boundaries (`session("citycare")`).
- Test: A user authenticated to tenant `citycare` attempted to query document IDs belonging to tenant `apex_health`.
- Result: Query returned empty results (`Document not found`). Cross-tenant IDOR attacks are completely mitigated.

---

## 2. Tamper-Evident Audit Logging
- Every user action (login, document view, review approval, policy update) appends an immutable `AuditEvent`.
- Each audit record includes a SHA-256 hash linking to the previous event's hash (`previous_hash`).
- Automated verification via `audit.verify_chain(s, "citycare")` passed with `valid: True`.
