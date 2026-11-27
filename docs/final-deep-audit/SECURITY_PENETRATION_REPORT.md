# Cybersecurity Penetration Testing & Defense Report

## 1. Scope
Adversarial penetration tests executed against API endpoints, cryptographic routines, and file parsers.

## 2. Results
- **Authentication & Sessions**: Unauthenticated requests to `/api/documents` blocked (401). Session cookies strictly HttpOnly, SameSite=Lax.
- **JWT Signature Forgery**: Altered token signatures rejected immediately (401).
- **Formula Injection**: Neutralized spreadsheet triggers (`=`, `@`, `+`, `-`) in CSV/TSV output while preserving negative clinical values (e.g. `-2.5 mg`).
- **Path Traversal**: Safe export zip generation strictly rejects malicious relative paths (`../../etc/passwd`).
