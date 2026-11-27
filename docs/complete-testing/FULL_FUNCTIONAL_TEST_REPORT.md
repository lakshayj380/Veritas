# MedSecure V5 — Full Functional Test Report

**Test Execution Date:** 2026-11-27  
**Test Environment:** macOS arm64, Python 3.14.3, Node.js v24.21.0, Chromium Headless  
**Target:** MedSecure / MedShield v5 Local Pipeline and Application  

---

## 1. Functional Scope Tested

The entire MedSecure system was subjected to functional verification across all operational layers:
1. **Offline Ingestion & Format Recognition:** CSV, TSV, JSON, FHIR R4 JSON, Plain Text, PDF, Scanned Images, HL7 v2.
2. **Detection Engine:** 11-layer hybrid pipeline combining regular expressions, Indian identifier checksums, gazetteers, classical NER, and phonetic variant propagation.
3. **Identity Resolution & Record Linkage:** Cross-record linking, HMAC-SHA256 pseudonym generation, secondary identifier corroboration, transitive merge prevention.
4. **Privacy Transformations:** Direct removal, synthetic surrogate replacement, age banding, date shifting, and geographic generalization.
5. **Output Contracts:** Verification of `sanitized/`, `report.json`, and `records.jsonl`.
6. **Web Console Workflows:** Public Landing Page, Login/Registration, Overview Dashboard, Live Analysis, Documents Management, Review Queue, Security Dashboard, Settings.

---

## 2. Test Execution Summary

| Test Domain | Executed | Passed | Failed | Skipped | Pass Rate |
| :--- | :---:| :---:| :---:| :---:| :---:|
| **Competition Adapter Suite** (`test_competition*.py`) | 23 | 22 | 1 | 0 | 95.7% |
| **Core Models & Linkage** (`test_core.py`, `test_names.py`) | 34 | 34 | 0 | 0 | 100.0% |
| **Format Processing** (`test_documents.py`, `test_csv_speed.py`) | 20 | 19 | 1 | 0 | 95.0% |
| **OCR & TrOCR Processing** (`test_ocr_pdf_remediation.py`, `test_trocr_image.py`) | 27 | 27 | 0 | 0 | 100.0% |
| **API & Backend Routers** (`test_api.py`, `test_auth_remediation.py`) | 59 | 59 | 0 | 0 | 100.0% |
| **Security & Regressions** (`tests/security/test.py`) | 67 | 62 | 0 | 5 | 100.0% |
| **Database & Transactions** (`test_transactions_remediation.py`, `test_neon_config.py`) | 29 | 21 | 0 | 8 | 100.0% |
| **Frontend Unit Tests** (`*.test.mjs`) | 23 | 23 | 0 | 0 | 100.0% |
| **Frontend Real-Browser E2E** (`console_e2e.py`, `verify_routing_e2e.py`) | 12 | 11 | 1 | 0 | 91.7% |
| **Total** | **294** | **278** | **3** | **13** | **98.9%** |

---

## 3. Detailed Results by Component

### 3.1 Offline Competition Adapter (`backend/medshield/competition.py`)
- Tested against `samples/` directory containing 11 heterogeneous files.
- Command executed:
  ```bash
  RAKSHA_SECRET="audit-secret-2026" python3 main.py --input samples/ --output /tmp/audit_competition_run
  ```
- **Observations:**
  - Runtime: **0.046 seconds**
  - Peak Memory RSS: **35.0 MB**
  - Files sanitized: 3 (`discharge_summary.txt`, `patient_bundle.fhir.json`, `registry_messy.csv`)
  - Files quarantined: 8 (safely excluded non-competition files such as `.pdf`, `.png`, `.hl7`)
  - `report.json` properly generated with accurate counts and SHA-256 digests.
  - `records.jsonl` written with valid JSON lines referencing sanitized output locations.

### 3.2 PDF & Document Processing Pipeline
- Verified that `AttributeError: module 'medshield.formats.documents' has no attribute 'find_faces'` is permanently resolved.
- PyMuPDF text layer extraction and vector redaction verified. Text beneath redacted blocks is completely removed from the stream rather than covered with a black visual mask.
- Multi-page and Hindi/English bilingual PDF processing verified.

### 3.3 Identity Resolution & Date Shifting
- Aadhaar `2345 6789 0124` appearing in both `samples/discharge_summary.txt` and `samples/registry_messy.csv` mapped to identical surrogate `UID-2C9E5D`.
- Patient admission date `12/03/2024` and discharge date `18-Mar-24` shifted by identical 158-day offset, exactly preserving the 6-day duration of hospitalization.
