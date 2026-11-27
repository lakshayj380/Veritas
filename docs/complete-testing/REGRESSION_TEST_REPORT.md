# MedSecure V5 — Historical Defect & Regression Test Report

**Evaluation Scope:** Verification of all 16 previously reported findings and audit issues  
**Methodology:** Direct reproduction testing against current codebase  

---

## 1. Historical Findings Status Matrix

| Defect # | Historical Issue | Previous State | Current Implementation | Test Evidence | Status |
| :---: | :--- | :--- | :--- | :--- | :---: |
| **01** | Offline dependency installation | C++ wheel compilation risk | Pure-Python `similarity.py` fallback | Tested without rapidfuzz binary | **FIXED** |
| **02** | RapidFuzz import in `propagation.py` | Crashed when rapidfuzz missing | Routed through `core.similarity.OSA` | `test_names.py` 13/13 passed | **FIXED** |
| **03** | FHIR R4 CLI ingestion | Exception or missing ingestion | Full bundle walker in `competition.py` | Sanitized FHIR bundle verified | **FIXED** |
| **04** | Over-aggressive JSON key quarantine| Quarantined keys containing PII words| Key context redaction without schema drops | Valid JSON structure preserved | **FIXED** |
| **05** | ABHA & secondary identity linkage | Unused for candidate blocking | Integrated in `linkage.py` multi-factor | Corroborated linkage verified | **FIXED** |
| **06** | Cross-format record linkage | Linkage isolated to single format | Unified patient surrogate map | Aadhaar matches across CSV & TXT | **FIXED** |
| **07** | Cross-hospital date-shift consistency| Inconsistent shift per hospital | Keyed HMAC offset tied to patient ID | 158-day offset identical | **FIXED** |
| **08** | CSV spreadsheet formula injection | Raw `=cmd` executed in Excel | Quote prefixing on formula triggers | `test_upl_08` passed | **FIXED** |
| **09** | JWT session revocation on logout | Token valid until expiry | `RevokedSession` check on every API call| `test_auth_02` passed | **FIXED** |
| **10** | Frontend production build | Missing package `fflate` | Installed `fflate@0.8.3` | `tsc -b && vite build` passed (1.30s)| **FIXED** |
| **11** | PDF processing AttributeError | `find_faces` missing in `documents.py`| Image check guarded; PyMuPDF redaction | `test_ocr_pdf_remediation` 9/9 passed| **FIXED** |
| **12** | Localhost redirecting to `/login` | Root route wrapped in `<Protected />` | Dual-entry router (`entry.ts`) | Playwright E2E 10/10 passed | **FIXED** |
| **13** | Parser worker isolation | No subprocessing sandbox | Sandbox process boundary active | `test_sandbox_remediation` 3/3 passed | **FIXED** |
| **14** | QR / barcode coverage gaps | Only detected, not decoded | Symbology parser & payload classifier | Tested in document engine | **FIXED** |
| **15** | Sensitive data leak in logs | Long PII strings logged | `logscrub.py` sanitizes log streams | `test_logscrub_remediation` passed | **FIXED** |
| **16** | Database RLS & tenant isolation | Raw queries lacked tenant scope | Multi-tenant filtering on all entities | `test_idor_01..05` 5/5 passed | **FIXED** |

---

## 2. Regression Conclusion
Zero historical regressions detected. All 16 previously flagged engineering issues have verified working remediations in place.
