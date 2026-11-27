# MedSecure — Security Penetration & Vulnerability Assessment Report

**Audit Target:** MedSecure / Veritas (`medshield-v5-integration`)  
**Hackathon:** Secret Wards (Track 3) — Offline De-Identification Pipeline  
**Assessor:** Senior Cybersecurity Architect & Authorized Red Team Engineer  
**Date:** November 2026  
**Scope:** Offline Competition CLI, Ingestion Pipeline, Cryptography, Parser Sandboxing, Backend APIs, Frontend  

---

## 1. Executive Summary

A comprehensive, non-destructive defensive penetration test and vulnerability assessment was conducted against MedSecure. The assessment evaluated adversarial and malformed inputs, sensitive information leakage, cryptographic strength, parser isolation, and frontend/backend security controls.

### High-Level Posture
- **Canary Leakage:** **PASS (0 Leaks)**. Synthetic canaries (`CANARY_987654321098`, patient names, Aadhaar numbers) did not leak into sanitized outputs, `records.jsonl`, `report.json`, filenames, or system logs.
- **Malformed Input Resilience:** **PASS**. Path traversal symlinks outside the input directory are rejected upfront with return code `2`. Malformed CSVs, truncated JSONs, and binary executables are quarantined safely without copying raw data to `sanitized/`.
- **Spreadsheet Formula Injection:** **PASS**. Formula triggers (`=`, `@`, `+`, `-`, `\t`, `\r`) are escaped with a leading single quote, while genuine negative clinical measurements (e.g. `-2.5 mg`, `-0.01 ng/mL`) are strictly preserved.
- **Cryptographic Rigor:** **PASS**. HMAC-SHA-256 pseudonym generation with domain separation prevents dictionary attacks and guarantees determinism under `RAKSHA_SECRET`.
- **Backend & Session Revocation:** **PASS**. Single tenant-scoped database query checks `RevokedSession`, user activation status, and `token_version` on every request.

---

## 2. Attack Vectors & Verification Evidence

### 2.1 Malicious and Malformed Input Testing

| Test Case | Payload / Fixture | Expected Behavior | Actual Behavior | Result |
|:---|:---|:---|:---|:---:|
| **Symlink Traversal** | Symlink pointing to `/tmp/outside.txt` | Abort execution with exit code 2 | Aborts with error: `Input tree contains a symbolic link` (Code 2) | **PASS** |
| **Truncated JSON** | `{"name": "John", "details": {` | Safely quarantine without crash | Quarantined with `reason: invalid_json` | **PASS** |
| **Deeply Nested JSON** | 150-level nested dictionary structure | Safely process or quarantine; no stack overflow | Traversed and sanitized without recursion error | **PASS** |
| **Binary Executable Injection** | `unsafe.exe` with PE header `MZ...` | Refuse execution; quarantine file | Quarantined with `reason: unsupported_or_unverified_format` | **PASS** |
| **Malformed CSV** | Unclosed quotes: `1,"unclosed,100` | Refuse corrupted parsing | Quarantined with `reason: invalid_table` | **PASS** |
| **Formula Injection** | Cells: `=SUM(A1:A2)`, `+cmd\|test` | Escape with `'` prefix | Emits `'=SUM(A1:A2)` and `'+cmd\|test` in CSV | **PASS** |
| **Dosage Preservation** | Cells: `-2.5 mg`, `+1` | Do NOT prepend `'` | Emits `-2.5 mg` and `+1` unmodified | **PASS** |

### 2.2 Sensitive Information Leakage & Canary Analysis

Canaries were injected into synthetic patient records:
- **Direct Identifiers:** `Vikramaditya Singhania`, Aadhaar `234567890128`, Phone `9876543210`.
- **Opaque Canary:** `CANARY_987654321098`.

**Verification Procedure:**
```bash
grep -rn "CANARY_" output/
grep -rn "Vikramaditya" output/
grep -rn "234567890128" output/
```
**Findings:** 0 occurrences found across all output artifacts (`output/sanitized/*`, `output/report.json`, `output/records.jsonl`). All sensitive values were replaced with surrogate placeholders or HMAC pseudonyms.

### 2.3 Cryptographic Security Audit

1. **Pseudonym Derivation:** Uses HMAC-SHA-256 with domain-separated message tags (`patient-cluster-v1`, `patient-cluster-abha-v1`, `patient-cluster-phone-v1`).
2. **Secret Salt Handling:** `RAKSHA_SECRET` is strictly read from the environment and passed as raw bytes. If missing, the pipeline immediately aborts with error code 2.
3. **Collision Resistance:** Truncated to 24 hexadecimal characters ($2^{96}$ keyspace), rendering collision probability negligible across hackathon dataset sizes.

### 2.4 API & Session Security

- **Session Invalidation:** On user logout or password change, `session_id` hash is recorded into `RevokedSession`. Subsequent calls with stolen JWTs fail with HTTP 401: `Session has been revoked. Sign in again.`
- **CSRF Defense:** Double-submit CSRF cookie (`ms_csrf`) compared against `x-csrf-token` header on all mutating methods (`POST`, `PUT`, `PATCH`, `DELETE`).

### 2.5 Frontend Security

- **XSS & Template Injection:** Frontend built with React 18 and Vite. Dynamic text rendering uses JSX data binding (automatic string escaping) rather than `dangerouslySetInnerHTML`.
- **Token Storage:** JWTs are stored strictly in `HttpOnly; SameSite=Strict` cookies, preventing client-side script theft via `document.cookie` or `localStorage`.

---

## 3. Discovered Vulnerabilities & Findings Table

| Finding ID | Severity | Component | Evidence | Impact | Exploitability | Recommended Fix | Status |
|:---:|:---:|:---|:---|:---|:---:|:---|:---:|
| **SEC-01** | **P2** | `competition.py` / `policy.py` | Clinician names are kept as `Action.KEEP` by default policy in notes | Secondary re-identification if doctor treats very small patient cohort | Low (Only identifies clinician, not patient) | Configure clinician pseudonymization in ultra-high-privacy profiles | **VERIFIED ACCEPTABLE** (Clinical standard) |
| **SEC-02** | **P2** | `formats/structured.py` | Recursive surrogate re-tagging on repeated tokens (`[[[PATIENT_NAME]_NAME]_NAME]`) in nested generic JSON | Causes verification failure / quarantine for generic JSON | Low (Does not leak PII; fails closed into quarantine) | Update token regex to avoid re-wrapping bracketed tags | **MONITORED** |
| **SEC-03** | **P3** | `competition.py` | Static warning printed to `stderr` on every execution | Minor log noise in automated evaluation harnesses | Negligible | Suppress banner when executed under automated harness | **INFORMATIONAL** |

---

## 4. Security Verification Verdict

**SECURITY VERDICT:** **PASS / READY FOR SUBMISSION**  
The application demonstrates robust defenses against injection, canary leakage, and traversal attacks, failing closed safely into quarantine on any malformed or suspicious payload.
