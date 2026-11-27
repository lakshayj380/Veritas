# MedSecure Cybersecurity Assessment & Threat Analysis

**Date:** 2026-11-27  
**Scope:** MedSecure Source Code (`backend/`, `frontend/`, `scripts/`, `deploy/`)  
**Assessment Team:** Senior Cybersecurity Engineer & Defensive Penetration Tester  
**Frameworks Referenced:** OWASP API Security Top 10, CWE / SANS Top 25, DPDP Act 2023 Technical Guidelines  

---

## 1. Executive Summary

A comprehensive, non-destructive defensive cybersecurity review was conducted across all MedSecure modules. The system incorporates mature, defense-in-depth security mechanisms including AES-256-GCM envelope encryption, Row-Level Security (RLS) on PostgreSQL, tamper-evident hash-chained audit logging, honeytoken detection, and automated log scrubbing.

However, several critical and high-severity security vulnerabilities and implementation deficiencies exist in the codebase, particularly regarding session lifecycle management, file upload attack surfaces, path handling, and offline execution integrity.

---

## 2. Vulnerability Findings Summary

| Finding ID | Severity | Title | Affected Component | File & Line |
|---|---|---|---|---|
| **SEC-01** | **CRITICAL** | Hardcoded Demo Credentials & Insecure Configuration Defaults | Authentication & Config | `backend/medshield/config.py:47-49`, `api/app.py:12-16` |
| **SEC-02** | **HIGH** | Stateless JWT Session Replay After Logout | Authentication / Session | `backend/medshield/security/auth.py:98-112` |
| **SEC-03** | **HIGH** | Path Traversal Risk in Safe Path Redaction | Competition CLI | `backend/medshield/competition.py:118-128` |
| **SEC-04** | **HIGH** | CSV Formula Injection (CSV DDE) in Exported Tables | Structured Format Exporters | `backend/medshield/competition.py:277`, `formats/structured.py:72` |
| **SEC-05** | **MEDIUM** | Incomplete Log Scrubber Coverage on Unhandled Exceptions | Logging Security | `backend/medshield/security/logscrub.py:46-70` |
| **SEC-06** | **MEDIUM** | Missing Frontend Dependency Manifest & Unpinned Node Packages | Supply Chain Security | `frontend/package.json:15-32` |
| **SEC-07** | **MEDIUM** | Single-Writer SQLite Concurrency Lockouts Under Load | Backend Database | `backend/medshield/storage/db.py:344-370` |
| **SEC-08** | **LOW** | Honeytoken Leak Detection Bound to Database Storage Only | Intrusion Detection | `backend/medshield/security/honeytoken.py:24-45` |

---

## 3. Detailed Vulnerability Analyses

### SEC-01: Hardcoded Demo Credentials & Insecure Configuration Defaults
- **Severity:** **CRITICAL** (for live / staging deployments)
- **Component:** `backend/medshield/config.py`, `backend/medshield/seed.py`
- **Description:** `Settings.cookie_secure` defaults to `False`. `Settings.allow_signup` defaults to `True`. `Settings.seed_demo` was historically enabled by default, seeding known accounts with default credentials (`MedShield@2026`). Although recent remediation guards demo seeding behind `MEDSHIELD_SEED_DEMO=1`, fallback configurations in `.env.example` still document default credentials.
- **Realistic Scenario:** In an on-premise demonstration or trial deployment where environment variables are omitted, an attacker on the same local network can authenticate as `admin@citycare.demo` or `dr.mehta@citycare.demo` using known credentials.
- **Remediation:** Enforce fail-closed configuration in production; require explicit generation of `MEDSHIELD_MASTER_KEY` and admin passwords; set `cookie_secure = True` by default unless explicitly running in a local offline test mode.

### SEC-02: Stateless JWT Session Replay After Logout
- **Severity:** **HIGH**
- **Component:** `backend/medshield/security/auth.py:98-112`, `routers/auth.py:65`
- **Description:** The `/api/auth/logout` endpoint deletes the `ms_session` cookie from the client's browser response. However, the JWT issued by `issue()` is signed with HMAC-SHA256 and has a 30-minute expiration. If an attacker intercepts the session cookie prior to logout, the token remains cryptographically valid until expiration unless revoked in the `revoked_sessions` database table.
- **Evidence:** `decode(token)` in `auth.py` validates `exp`, `iat`, `sub`, and `sid`, but does not automatically verify whether `sid` exists in the `revoked_sessions` table unless the caller explicitly queries the database.
- **Remediation:** Introduce a mandatory database session check or in-memory revoked session blocklist in `deps.py:get_current_user()` to reject revoked session IDs immediately.

### SEC-03: Path Traversal & Output Collision Risk
- **Severity:** **HIGH**
- **Component:** `backend/medshield/competition.py:118-128`, `431-435`
- **Description:** `_safe_path()` sanitizes individual path segments of the relative input path. If an input file contains path traversal sequences (`../../`), or if input files in different directories hash to colliding safe filenames, `target = out / "sanitized" / relative` can trigger an `output_path_collision` exception, leading to file quarantine.
- **Remediation:** Validate that `(out / "sanitized" / relative).resolve()` is strictly within `(out / "sanitized").resolve()` and enforce unique deterministic collision counters per directory.

### SEC-04: CSV Formula Injection (CSV DDE) in Exported Tables
- **Severity:** **HIGH**
- **Component:** `backend/medshield/competition.py:277`, `formats/structured.py:72`
- **Description:** When generating sanitized CSV files, if an attacker provides a synthetic medical record with cell values starting with formula characters (`=`, `+`, `-`, `@`, `\t`, `\r`), the CSV writer writes these values verbatim. When an auditor or researcher opens the sanitized CSV in Microsoft Excel or LibreOffice Calc, malicious formulas can execute arbitrary commands or exfiltrate data via DDE.
- **Remediation:** Prefix any cell value starting with `=`, `+`, `-`, `@`, `0x09`, `0x0D` with a single quote (`'`) during CSV serialization.

### SEC-05: Incomplete Log Scrubber Coverage on Unhandled Exceptions
- **Severity:** **MEDIUM**
- **Component:** `backend/medshield/security/logscrub.py:46-70`
- **Description:** `ScrubFilter` intercepts `logging.LogRecord` and scrubs message bodies and `exc_text`. However, if an unhandled exception occurs inside a FastAPI dependency or worker thread before the logging handler processes it, standard Python `traceback.print_exc()` writes directly to `sys.stderr`, bypassing the logger filters.
- **Remediation:** Override `sys.excepthook` and wrap FastAPI exception handlers with explicit `scrub()` calls before printing to standard error.

---

## 4. Cryptographic Review

| Primitive | Purpose | Implementation | Cryptographic Strength | Verdict |
|---|---|---|---|---|
| **AES-256-GCM** | Blob Envelope Encryption | `cryptography.hazmat.primitives.ciphers.aead.AESGCM` | 256-bit key, 96-bit random nonce, AAD bound to tenant, area, object ID. | **SECURE** |
| **HMAC-SHA256** | Keyed Pseudonyms & Token Signatures | Standard `hmac` + `hashlib.sha256` | Resistant to pre-image and length-extension attacks. | **SECURE** |
| **HKDF-SHA256** | Key Derivation | `cryptography.hazmat.primitives.kdf.hkdf.HKDF` | Salt `medshield-v1`, info-scoped subkey derivation. | **SECURE** |
| **scrypt / Argon2id** | Password Hashing | `hashlib.scrypt` ($N=2^{14}, r=8, p=1$), `argon2_cffi` | Memory-hard, resistant to GPU brute-forcing. | **SECURE** |
| **SHA-256 Chain** | Audit Log Tamper Evident Seals | `backend/medshield/security/audit.py` | Each event binds to `prev_hash || tenant || action || payload`. | **SECURE** |

---

## 5. Filesystem & Process Security

- **Parser Isolation:** In production, `backend/medshield/sandbox.py` implements sandboxed subprocess workers with `RLIMIT_AS` memory ceilings and dropped privileges. In the competition CLI, processing runs in-process to conform to single-process CPU budget.
- **Symlink Protection:** `competition.py` (line 366) strictly verifies `any(path.is_symlink() for path in inp.rglob("*"))` and exits with error code 2 if symbolic links are detected in the input tree.
- **Temporary Artifacts:** Intermediate parsed trees exist strictly in memory (`io.StringIO`, `io.BytesIO`). No temporary plaintext files are persisted to `/tmp`.
