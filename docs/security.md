# Security

Design stance: **assume breach**. Every layer exists so that what an attacker reaches is useless (encrypted), detected (audited, alerted) or traceable (fingerprinted). Status: **Built** means implemented and tested in this repository; **Roadmap** means designed but not built.

## Threat model and controls

| Threat | Control | Status | Evidence |
|---|---|---|---|
| Stolen database or disk | Per-object AES-256-GCM data key, 96-bit random nonce, AAD binding tenant + area + object id. Data keys wrapped by a per-tenant key (HKDF from a master key outside the DB, or **Vault Transit**). Filenames encrypted too. | Built | `security/crypto.py`, `security/keys.py`; live **breach drill** searches every table, the raw DB file and every blob for plaintext |
| Blob swapped between tenants or objects | AES-GCM associated data fails authentication | Built | `crypto.aad()` |
| Cross-tenant access (IDOR, forgotten `WHERE`) | PostgreSQL **row-level security**, `FORCE`d on every tenant table, `app.tenant_id` set per transaction; app role `NOSUPERUSER NOBYPASSRLS`; app-level tenant filters as a second layer | Built | `storage/db.py`, `tests/test_rls.py` (runs against real PostgreSQL in CI), `deploy/postgres/10-app-role.sh` |
| Insider browsing | RBAC with separation of duties; per-document object checks (owner / assigned reviewer / privacy officer); admins cannot read content; uploader cannot approve when workspace two-person approval is enabled | Built | `security/rbac.py`, `tests/test_api.py` |
| High-risk actions | Workspace-controlled **step-up** re-authentication (5 min by default) for findings, source text, original pages/download and deletion. Off for new solo workspaces; existing workspace defaults remain on | Built | `/api/auth/step-up` |
| Session theft / CSRF / XSS | Session JWT in HttpOnly, SameSite=Strict cookie (never in browser storage); double-submit CSRF header on every write; strict CSP (`script-src 'self'`, no inline, self-hosted fonts); `no-store` on all API responses | Built | `api/deps.py`, `api/app.py` |
| Credential stuffing | scrypt (N=2^14) password hashes; login throttling per account + IP; sign-up throttled per IP; password policy (length first, no email/name, common passwords refused) | Built | `security/auth.py`, `security/alerts.py` |
| Stale access after offboarding | Every request re-reads the account: removed members and role changes apply on the next request, not at session expiry | Built | `api/deps.py`; `tests/test_api.py::test_team_management_and_immediate_revocation` |
| Silent intrusion | **Honeytoken patients**: realistic decoys that no workflow touches. Any content access raises a high-severity alert (the response looks normal) | Built | seeded `vip_admission_note.txt`; `tests/test_api.py::test_honeytoken_access_raises_alert` |
| Bulk exfiltration | Sliding-window limits on exports, downloads, original access and playground; alerts on breach | Built | `security/alerts.py` |
| Leaked released file: who? | Research exports use **recipient-salted surrogates**, so every copy is unique. The trace tool matches a leaked text or file to its export and recipient | Built | `services.trace_leak`; UI: Security → Leak tracing |
| Audit tampering | Per-tenant **hash chain** `h_n = SHA-256(h_{n-1} ‖ event)`; verification reports the first broken event. Events are recorded with the action's transaction and **sealed** into the chain right after commit, in insertion order, under a lock (plus a PostgreSQL advisory lock); `UNIQUE(tenant, seq)` makes any conflict fail loudly | Built | `security/audit.py`; tests tamper with an event, and hammer the chain from 8 threads |
| PII in logs | The detector scrubs every log line and every audit detail before writing; request bodies are never logged | Built | `security/logscrub.py` |
| Malicious upload (spoofed type, bombs, parser exploits) | Magic-byte detection, size limits, separate process and timeout; resource limits and network namespace are best-effort. Failures do not block processing and the worker inherits environment variables. | Partial; production blocker | `sandbox.py`; `/api/system` reports `network_isolated` but does not establish filesystem or secret isolation |
| Released before verified | Fail-closed state machine; approval bound to SHA-256; export re-checks the hash; incomplete checks never pass | Built | `services.py` |
| Right to erasure | **Deletion**: removes live wrapped data keys, ciphertext, versions and exports while retaining audit events. Independent older backups may contain keys and ciphertext and require a separate retention/erasure policy; downloaded copies cannot be recalled | Built | `/api/documents/{id}/shred` |
| Container escape / lateral movement | Non-root user, read-only root FS, `cap_drop: ALL`, `no-new-privileges`, PostgreSQL and Vault on an **internal** network | Built (compose) | `Dockerfile`, `docker-compose.yml`; CI runs the image read-only with no capabilities |
| OIDC / MFA / WebAuthn (Keycloak) | Identity is behind one interface (`security/auth.py`), so swapping local accounts for OIDC does not touch authorisation | Roadmap | |
| WORM audit storage, SIEM (Wazuh) | Ship the hash-chained events to write-once storage | Roadmap | |
| Reversible pseudonymisation (token vault) | Disabled by design: surrogates are one-way HMAC; re-identification is not offered rather than simulated insecurely | Roadmap | |
| MicroVM / gVisor parser isolation, mTLS | Stronger than process + namespace isolation | Roadmap | |

## Key hierarchy

```
master key (32 bytes, outside the database: env var, 0600 key file, or Vault)
 ├── HKDF("kek:<tenant>:v<n>")      tenant key-encryption key (versioned, rotatable)
 │      └── wraps → per-object data key (random 256-bit) → AES-256-GCM(object, AAD)
 ├── HKDF("purpose:surrogate:<tenant>")   HMAC key for surrogates, date shifts and canaries
 └── HKDF("purpose:jwt-signing")          session signing key
```

With `VAULT_ADDR` and `VAULT_TOKEN` set, data keys are wrapped by Vault's Transit engine and the key-encryption key never leaves Vault (`docker compose --profile vault up`).

## Keyed canaries

The verifier must compare output against original values without keeping those values. It stores `HMAC(key, normalised value)` for every removed value, name token and phonetic key. A plain SHA-256 would not be safe: a 10-digit phone number has only 10^10 possibilities and its unkeyed hash is brute-forced in seconds. Neighbouring digit runs are also joined, so an Aadhaar split by a layout caption is still matched exactly.

## Breach drill

`Security centre → Breach drill` (privacy officer / admin, audited) takes a probe such as a patient surname from the samples, then searches:

- every row of every table, as a full database dump would show it;
- the raw SQLite file and WAL (or the PostgreSQL tables);
- every encrypted blob on disk.

It shows raw samples of what is stored (wrapped keys, ciphertext prefixes). On the demo data the result is **0 hits**.

## Running it securely

- Set `MEDSHIELD_MASTER_KEY` from a secret manager (never commit `.env`).
- Serve behind HTTPS and set `MEDSHIELD_COOKIE_SECURE=1`.
- Use PostgreSQL (RLS) in any shared deployment; SQLite is for local development.
- Enable two-person approval once another privacy officer is available, and password confirmation as appropriate, in Settings.
- `MEDSHIELD_SEED_DEMO=0` disables demo documents, not the demo accounts. Replace or deactivate demo credentials before a shared deployment.
- Keep encrypted database/key backups outside the repository and apply a retention/erasure policy to them.
