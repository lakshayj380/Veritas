# Security audit (partial)

| Finding | Severity | Evidence and impact | Repair and retest |
|---|---|---|---|
| Known demo accounts seeded by default | Critical for exposed deployments | `app.py` called `seed_accounts()` unconditionally; `config.py` provided a known password. Existing accounts survive a configuration change. | New installations seed only when `MEDSHIELD_SEED_DEMO=1`; UI hides shortcuts otherwise. Isolated API suite uses explicit synthetic seeding. Existing deployments must remove or rotate accounts. |
| Session replay after logout | High | `auth.logout` deletes cookies but `security.auth.decode` accepts signed unexpired tokens without server revocation. | Not repaired; implement revocable sessions and test replay. |
| Firebase identity not verified | High | No Firebase backend integration exists. Local JWT identities are checked against backend users. | Not repaired. Do not deploy as Firebase-backed auth. |
| Long log messages bypass scrub | High | Previous `logscrub.scrub` returned the first 20,000 characters without filtering when length exceeded the limit. | Truncate then scrub; regression test passes. Scrubbing is heuristic, and tracebacks/other loggers are not proven safe. |
| Local HTTP cookie defaults | High in production | `config.py` defaults `cookie_secure` to false. | Configure HTTPS and `MEDSHIELD_COOKIE_SECURE=1`; production fail-closed configuration not implemented. |
| OCR unavailable | High for image/PDF release | Required OCR rescan reports incomplete; two PDF tests fail. | Install and configure Tesseract and languages; do not bypass verification. |

Tenant and role enforcement, CSRF, upload limits, encrypted storage and audit checks exist and are exercised by some isolated tests. A complete endpoint-by-endpoint penetration test, dependency vulnerability assessment, external telemetry review and production security validation were not performed. Rate limiting is process-local. The scrubber cannot guarantee removal of all medical information.
