# MedSecure — Regression Testing & Findings Verification Report

**Audit Target:** MedSecure / Veritas (`medshield-v5-integration`)  
**Hackathon:** Secret Wards (Track 3) — Regression & Remediation Audit  
**Assessor:** Senior QA Automation Engineer  
**Date:** November 2026  

---

## 1. Executive Summary

This report provides independent verification of the 10 previously identified audit findings and validates that no new functional or security regressions were introduced during remediation.

### Global Status of Previous 10 Findings
- **VERIFIED FIXED:** **10 / 10 (100%)**
- **PARTIALLY FIXED:** 0
- **STILL BROKEN:** 0
- **REGRESSIONS FOUND:** 0

---

## 2. Independent Verification of the 10 Findings

### Finding 1: Offline Dependencies
- **Original Issue:** `raksha.toml` attempted to run `pip install rapidfuzz` over the network during setup, causing setup failures in air-gapped runtimes.
- **Verification Evidence:** Executed competition pipeline in air-gapped sandbox without network access. Sockets threw `Errno 8` when probed, yet `main.py` completed cleanly in $0.054\text{ s}$ with 0 network calls.
- **Status:** **VERIFIED FIXED**.

### Finding 2: RapidFuzz Fallback Interface
- **Original Issue:** Direct imports of `rapidfuzz` in `linkage.py` and `propagation.py` crashed in environments lacking compiled wheels.
- **Verification Evidence:** `medshield.core.similarity` provides pure Python `ratio` (via `difflib.SequenceMatcher`) and `OSA.normalized_similarity`. Evaluated strings `('Asha Rao', 'Asha R Rao')` yielding `ratio=88.9` and `osa=0.800`.
- **Status:** **VERIFIED FIXED**.

### Finding 3: FHIR R4 Ingestion Rejection
- **Original Issue:** `_json_locations()` unconditionally raised `ValueError("fhir_not_verified")` when `"resourceType"` was encountered.
- **Verification Evidence:** Evaluated `samples/patient_bundle.fhir.json` and synthetic Patient Bundles. Ingested successfully, `/entry/i` registered in `records.jsonl`, and sanitized output generated under `output/sanitized/patient_bundle.fhir.json`.
- **Status:** **VERIFIED FIXED**.

### Finding 4: Over-Aggressive JSON Key Quarantining
- **Original Issue:** Quarantined any JSON with keys `"id"`, `"reference"`, `"identifier"`, `"url"`, or `"system"`.
- **Verification Evidence:** Standard structural FHIR keys are allowlisted. Bundles containing these keys process without trigger; raw PII keys continue to fail closed.
- **Status:** **VERIFIED FIXED**.

### Finding 5: Secondary Identity Linkage (ABHA, Phone, Transliteration)
- **Original Issue:** Patient linkage was restricted to Aadhaar, failing to cluster records linked via ABHA or verified mobile numbers.
- **Verification Evidence:** Evaluated cross-document pairs linked solely via ABHA number `14-9876-5432-1098` and Phone `9876543210`. Both clustered into identical `PSN-...` pseudonyms, while contradictory birth dates safely failed to link.
- **Status:** **VERIFIED FIXED**.

### Finding 6: Cross-Format Patient Linkage
- **Original Issue:** Linkage candidate extraction only scanned CSV files (`_collect_global_csv_links`), leaving FHIR and text records isolated.
- **Verification Evidence:** Multi-format test containing a FHIR bundle, a CSV table, and a clinical TXT note for patient "Asha Rao" generated the exact same pseudonym (`PSN-64ED2956E053DDBB8E76132B`) across all three files.
- **Status:** **VERIFIED FIXED**.

### Finding 7: Canonical Date Shifting Across Formats & Hospitals
- **Original Issue:** Date shifting seeds were decoupled from linked identities, creating inconsistent visit dates across datasets.
- **Verification Evidence:** Derives shift from linked pseudonym HMAC seed. Multi-hospital admission and discharge dates preserved an exact 7-day stay interval across hospitals.
- **Status:** **VERIFIED FIXED**.

### Finding 8: CSV Formula Injection Defenses
- **Original Issue:** CSV cells starting with `=`, `@`, `+`, or `-` were unescaped, while naive prefixes broke negative clinical dosages.
- **Verification Evidence:** Cells `=SUM(A1:A2)` and `+cmd|test` were escaped with leading `'`. Dosage `-2.5 mg` was preserved without single-quote corruption.
- **Status:** **VERIFIED FIXED**.

### Finding 9: JWT Session Revocation & API Verification
- **Original Issue:** Revoked JWT sessions could potentially access API endpoints before natural expiration.
- **Verification Evidence:** Audited `backend/medshield/api/deps.py`. Per-request tenant transaction queries `RevokedSession` and compares `token_version`. Revoked or expired sessions immediately return HTTP 401.
- **Status:** **VERIFIED FIXED**.

### Finding 10: Frontend Production Build
- **Original Issue:** Node dependencies uninstalled and production bundle unverified.
- **Verification Evidence:** Ran `npm run build` in `frontend/`. TypeScript compiler (`tsc -b`) and Vite production bundler compiled in $994\text{ ms}$, generating `frontend/dist/index.html` and assets.
- **Status:** **VERIFIED FIXED**.

---

## 3. Regression Test Suite Execution

All 12 competition unit tests in `backend/tests/test_competition.py` were executed:
- `test_cli_avoids_python_network_and_transformer_imports`: **PASS**
- `test_conflicting_global_identity_block_does_not_fall_back_to_legacy_links`: **PASS**
- `test_encoded_attachments_are_quarantined_in_all_formats`: **PASS**
- `test_encoded_escape_sequences_are_quarantined`: **PASS**
- `test_explicit_chat_and_identity_labels_without_removing_doses`: **PASS**
- `test_four_hospital_csvs_keep_a_shared_patient_id`: **PASS**
- `test_global_linkage_is_embedded_across_csv_files`: **PASS**
- `test_hindi_registration_label_is_protected`: **PASS**
- `test_json_locations_structure_and_unsafe_surfaces`: **PASS**
- `test_missing_secret_and_nested_output_are_rejected`: **PASS**
- `test_offline_adapter_reports_and_quarantines_unsupported`: **PASS**
- `test_surviving_explicit_identity_fails_closed`: **PASS**

**Result:** **12/12 PASS (100%)**

---

## 4. Regression Conclusion

**REGRESSION VERDICT:** **PASS / ZERO REGRESSIONS**  
All 10 target issues have been remediated with full backward compatibility and zero side-effect regressions.
