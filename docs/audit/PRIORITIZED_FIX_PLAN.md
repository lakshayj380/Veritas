# Prioritized Remediation Roadmap

**Date:** 2026-11-27  
**Goal:** Transform MedSecure into a fully compliant, high-scoring Secret Wards hackathon submission  
**Auditor:** Lead Engineering Specialist  

---

## 1. Severity Levels & Priority Framework

- **P0 — Submission Blockers:** Issues that cause immediate execution failure, disqualification, or automatic zero in mandatory scoring categories.
- **P1 — Critical Correctness & Scoring Risks:** Issues that cause severe point deductions in PII detection, patient linkage, or format preservation.
- **P2 — Reliability & Integration Quality:** Operational improvements, concurrency safety, and full-stack connectivity.
- **P3 — Polish & Documentation:** UI enhancements and documentation consistency.

---

## 2. Actionable Remediation Items

```mermaid
flowchart TD
    P0_1[P0: Vendor Offline Wheels & Fix rapidfuzz Import] --> P0_2[P0: Support FHIR R4 & JSON in CLI]
    P0_2 --> P1_1[P1: Expand Patient Linkage beyond Aadhaar]
    P1_1 --> P1_2[P1: Fix Date Shifting Cross-Hospital Consistency]
    P1_2 --> P2_1[P2: Fix CSV Formula Injection]
    P2_1 --> P2_2[P2: Install Frontend Dependencies & Build SPA]
```

### P0 — Submission Blockers

#### Issue 1: Fix CLI Dependency Failure & Vendor Wheels for Offline Installation
- **Problem:** `python main.py` crashes with `ModuleNotFoundError: No module named 'rapidfuzz'`. Under offline execution, `pip install -r requirements.txt` cannot download wheels.
- **Root Cause:** Dependencies were in an uncommitted external virtualenv. `requirements.txt` lacks bundled wheels.
- **Remediation Plan:**
  1. Add a graceful fallback in `core/linkage.py` using `difflib.SequenceMatcher` when `rapidfuzz` is missing.
  2. Download/vendor `.whl` files for `rapidfuzz` and `indic-transliteration` into a `wheels/` directory.
  3. Update `raksha.toml` to: `setup = "pip install --no-index --find-links=wheels -r requirements.txt"`.
- **Effort:** 1 hour. **Priority:** P0.

#### Issue 2: Restore Native FHIR R4 & Nested JSON Processing in Competition CLI
- **Problem:** `competition.py` lines 199–200 explicitly raise `ValueError("fhir_not_verified")` and quarantine all FHIR inputs. Line 202 quarantines standard JSON keys.
- **Root Cause:** Overly conservative defensive guardrails added to avoid parsing vulnerabilities.
- **Remediation Plan:**
  1. Remove hardcoded `if "resourceType" in value: raise ValueError("fhir_not_verified")`.
  2. Connect `formats/structured.py`'s `JsonHandler` and `fhir_hint()` into `competition.py`.
  3. Redact FHIR `Patient.name`, `telecom`, `identifier`, and `birthDate` while preserving `resourceType`, `meta`, `coding`, `code`, `valueQuantity`.
- **Effort:** 3 hours. **Priority:** P0.

---

### P1 — Critical Correctness & Scoring

#### Issue 3: Expand Cross-Hospital Linkage Beyond Strict Aadhaar Triples
- **Problem:** Only records with valid 12-digit Aadhaar, exact `%Y-%m-%d` DOB, and 2-word names are linked. All other patient records receive `patient: null`.
- **Root Cause:** `cluster_validated_aadhaar` ignores ABHA IDs, UHIDs, phone numbers, and fuzzy date formats.
- **Remediation Plan:**
  1. Add secondary linkage passes on:
     - Sanitized ABHA ID (`14-digit` or `@abdm`).
     - Phone number (10-digit Indian mobile) + normalized name.
     - Multi-format DOB parser (`parse_date`).
  2. Extract linkage evidence from JSON and plain-text files, not just CSVs.
- **Effort:** 4 hours. **Priority:** P1.

#### Issue 4: Ensure Consistent Date Shifting Across Multiple Hospital Records
- **Problem:** In `protect/transform.py:patient_key()`, date offsets are keyed on `mrn:` first. When the same patient has different MRNs across hospitals, their records receive different date offsets.
- **Root Cause:** Lack of linking patient pseudonyms to the date-shift key.
- **Remediation Plan:** Pass the assigned `patient_pseudonym` into `protect_and_verify()` as the primary date-shift seed, guaranteeing identical timeline displacement across all hospitals for linked patients.
- **Effort:** 1.5 hours. **Priority:** P1.

---

### P2 — Reliability & Integration Quality

#### Issue 5: Mitigate CSV Formula Injection (CSV DDE)
- **Problem:** Exported CSV cells starting with `=`, `+`, `-`, `@` can trigger execution in spreadsheet viewers.
- **Remediation Plan:** In `_link_csv()` and `structured.py`, prepend `'` to any cell whose first character is in `{'=', '+', '-', '@', '\t', '\r'}`.
- **Effort:** 30 minutes. **Priority:** P2.

#### Issue 6: Install Frontend Dependencies & Verify SPA Build
- **Problem:** `frontend/node_modules` is missing.
- **Remediation Plan:** Run `npm install` in `frontend/` and run `npm run build` to verify `dist/` compilation.
- **Effort:** 30 minutes. **Priority:** P2.

---

### P3 — Enhancement & Polish

#### Issue 7: Live Benchmark Generation
- **Problem:** `Benchmark.tsx` displays hardcoded static results.
- **Remediation Plan:** Connect to dynamic backend test results via `/api/benchmark`.
- **Effort:** 2 hours. **Priority:** P3.
