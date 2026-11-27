# Hackathon Readiness Assessment & Estimated Scoring

**Competition:** Track 3 — Secret Wards  
**Evaluation Date:** 2026-11-27  
**Official Scoring Rubric:** 100 Points Total  
**Evaluator:** Hackathon Technical Evaluator  

---

## 1. Official Scoring Rubric Breakdown

| Category | Maximum Points | Current Estimated Score | Target Score (Post-Remediation) | Primary Risks / Deductions |
|---|---:|---:|---:|---|
| **Privacy Against Attacks** | 25 | **18 / 25** | **23 / 25** | Date-shifting keys on MRN, creating cross-hospital timeline discrepancies. Quasi-identifier protection relies on field-level redaction rather than systematic $k$-anonymity suppression. |
| **Personal Data Detection** | 20 | **16 / 20** | **19 / 20** | Strong 11-layer detector and Indic transliteration, but high-confidence thresholding in CLI quarantines files with low-confidence suggestions (`manual_review_required`). |
| **Medical Data Preservation** | 20 | **12 / 20** | **19 / 20** | Excellent eponymous and drug dictionaries (`clinical_terms.txt`), but **FHIR R4 inputs are quarantined**, resulting in 0 utility on FHIR test sets. |
| **Patient Identity Consistency** | 15 | **8 / 15** | **14 / 15** | Cross-hospital linkage fails on records lacking Aadhaar (ABHA, phone, UHID ignored). Singletons left unlinked (`null`). Non-CSV formats not linked. |
| **Output Quality & Validity** | 10 | **5 / 10** | **10 / 10** | Sanitized CSVs and reports are valid, but rich JSON and FHIR outputs fail contract because they are quarantined. |
| **Speed & Reliability** | 10 | **4 / 10** | **9 / 10** | Ingestion is fast (~13 ms/doc), but `main.py` fails on missing host package (`rapidfuzz`), preventing runtime execution. |
| **TOTAL** | **100** | **63 / 100** | **94 / 100** | **Current State: HIGH RISK / NOT SUBMISSION-READY** |

---

## 2. Readiness Verdict

### **Current Verdict: NOT READY**

#### Justification:
1. **Execution Failure:** `python main.py` cannot run in the fresh evaluation environment due to unvendored dependencies (`ModuleNotFoundError: No module named 'rapidfuzz'`).
2. **Format Disqualification:** FHIR R4 is explicitly quarantined in `competition.py`. If the evaluation set includes FHIR bundles (which is standard for Secret Wards Track 3), MedSecure will fail to process them.
3. **Severe Linkage Deductions:** Linkage evaluation will penalize records linked across hospitals via ABHA, phone numbers, or clinical notes, as MedSecure currently only clusters on Aadhaar.

---

## 3. Post-Remediation Outlook

If the **P0 and P1 remediation steps** from `PRIORITIZED_FIX_PLAN.md` are executed:
- Vendoring offline wheels resolves the startup blocker.
- Enabling FHIR R4 and JSON via `structured.py` recovers up to 15 points across Medical Data Preservation and Output Validity.
- Broadening linkage to include ABHA IDs and phone numbers recovers up to 6 points in Patient Identity Consistency.
- Potential competitive score increases from **63 / 100** to **94+ / 100**, placing the submission in top contention.
