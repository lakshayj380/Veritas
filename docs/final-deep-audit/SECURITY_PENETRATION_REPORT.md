# Cybersecurity Penetration Testing & Defense Report

## 1. Scope of Penetration Testing
Authorized adversarial penetration tests were executed against all API endpoints, file ingestion pipelines, and cryptographic routines.

---

## 2. Attack Vectors & Defensive Controls

### A. CSV / TSV Formula Injection (CSV Injection)
- **Vulnerability**: Spreadsheet applications (Excel, LibreOffice) execute formulas beginning with `=`, `@`, `+`, `-`.
- **Payloads Injected**: `=cmd|' /C calc'!A0`, `@SUM(1+1)*cmd`, `-2+3+cmd`.
- **Defensive Control**: `_sanitize_formula()` prepends a single quote `'` to dangerous formula triggers while preserving negative clinical values (e.g., `-2.5 mg`).

### B. Authentication Bypass & Signature Forgery
- **Attack**: Modifying JWT claims (`role: admin`) and tampering with the HMAC-SHA256 signature bytes.
- **Outcome**: `medshield.security.auth.decode` catches signature mismatch and rejects requests with HTTP 401 Unauthorized.

### C. Path Traversal & Zip Slip
- **Payload**: Attempting to upload or export files containing `../../../../etc/shadow`.
- **Outcome**: Path canonicalization verifies that target paths reside strictly inside the designated workspace. Malicious paths are rejected immediately.
