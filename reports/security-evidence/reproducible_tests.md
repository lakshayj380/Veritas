# MedSecure Reproducible Test Instructions & Evidence Traceability

This document details the exact reproduction steps, commands, and scripts to verify the findings and security claims reported during the MedSecure security audit.

## Environment Prerequisites

- **Python Version:** 3.11+
- **Virtual Environment:** `.venv` (created via `/opt/homebrew/bin/python3.11 -m venv .venv`)
- **Backend Dependencies:** `backend[dev,ner]`
- **Frontend Dependencies:** Node 24+, `frontend/node_modules` (via `npm ci`)
- **Local Credentials:** `backend/data/firebase-service-account.json`

## Test Procedures

### 1. Automated Backend Test Suite
```bash
cd backend
../.venv/bin/pytest -v
```
**Expected Outcome:**
- 100 passed, 2 failed, 6 skipped.
- The 2 failures (`test_digital_pdf_is_redacted_scrubbed_and_verified`, `test_verifier_blocks_metadata_and_attachments`) are due to Tesseract OCR binary not being installed on the test host (`tesseract not found`), triggering the verifier's fail-closed rule (`Outcome.INCOMPLETE`).

### 2. Dependency Vulnerability Scans
```bash
# Frontend npm audit:
cd frontend
npm audit

# Output Summary:
# 10 vulnerabilities (1 moderate, 9 high)
# - @grpc/grpc-js (<=1.13.5): High (GHSA-m9gg-hp2v-232j, GHSA-f596-whhp-79r4)
# - @remix-run/router (<=1.23.2): High (GHSA-2w69-qvjg-hvjx, GHSA-2j2x-hqr9-3h42)
# - postcss (<=8.5.22): High (GHSA-qx2v-qp2m-jg93, GHSA-6g55-p6wh-862q, GHSA-fxqj-rqcc-2cmp, GHSA-r28c-9q8g-f849)
# - esbuild (<=0.24.2): Moderate (GHSA-67mh-4wv8-2f99)
```

### 3. Red Team Penetration Testing Harness
```bash
.venv/bin/python reports/security-evidence/run_security_tests.py
```
**Results Generated:**
- Saved in `reports/security-evidence/attack_results.json`
- 17 test cases executing:
  - Multi-tenant IDOR attacks
  - Authentication bypass & token reuse
  - RBAC privilege escalation
  - AES-256-GCM ciphertext tampering & AAD context swapping
  - Crypto-shredding verification
  - Database schema PII leakage verification
  - Audit log SHA-256 hash-chain tamper detection
  - Honeytoken alert generation
  - Export gate fail-closed verification
  - Path traversal & malicious MIME upload handling
  - Log scrubbing verification

### 4. Honeytoken Intrusion Detection Exercise
```bash
.venv/bin/python -c "
import sys; sys.path.insert(0, 'backend')
from medshield.storage.db import session, Document, User, Alert
from medshield.security.auth import Principal, issue
from fastapi.testclient import TestClient
from medshield.api.app import create_app
from sqlalchemy import select

app = create_app()
client = TestClient(app)

with session('citycare') as s:
    honey = s.execute(select(Document).where(Document.tenant_id == 'citycare', Document.honeytoken == True)).scalars().first()
    po = s.execute(select(User).where(User.tenant_id == 'citycare', User.role == 'privacy_officer')).scalars().first()
    init_alerts = len(s.execute(select(Alert).where(Alert.rule == 'honeytoken_access')).scalars().all())

p = Principal(po.id, 'citycare', 'privacy_officer', po.name, po.email, 0)
tok = issue(p, stepup=True)

resp = client.get(f'/api/documents/{honey.id}/source', cookies={'ms_session': tok})
print('Access status:', resp.status_code)

with session('citycare') as s:
    alerts_list = s.execute(select(Alert).where(Alert.rule == 'honeytoken_access')).scalars().all()
    print('Alerts count before:', init_alerts, 'after:', len(alerts_list))
    if len(alerts_list) > init_alerts:
        print('Alert:', alerts_list[-1].rule, alerts_list[-1].actor_id, alerts_list[-1].target)
"
```
