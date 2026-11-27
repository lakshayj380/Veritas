# Missing Features and Implementation Gaps

**Date:** 2026-11-27  
**Project:** MedSecure (Veritas)  
**Evaluator:** Senior Full-Stack Architect & Hackathon Compliance Specialist  

---

## 1. Summary of Gaps

While MedSecure contains advanced algorithmic modules and documentation, a critical discrepancy exists between the advertised architecture (in `README.md`, `ARCHITECTURE.md`, `compliance.md`) and the actual implementation in `backend/medshield/competition.py` and `frontend/`.

---

## 2. Categorized Gaps

### 2.1 Category 1: Missing Features (Required by Hackathon)

1. **FHIR R4 Format Ingestion & Sanitization in Competition CLI:**
   - **Requirement:** Support FHIR R4 bundles, Patient resources, Condition, Encounter, and MedicationRequest resources.
   - **Actual State:** In `backend/medshield/competition.py` (line 199–200), the code explicitly rejects any JSON containing `"resourceType"` with `raise ValueError("fhir_not_verified")`. FHIR files are 100% quarantined instead of processed.
   - **Note:** `backend/medshield/formats/structured.py` already contains a partial FHIR tree walker (`fhir_hint()`), but `competition.py` intentionally bypassed it.

2. **Cross-Document Patient Linkage for Non-CSV Formats:**
   - **Requirement:** Link records across hospitals whether they are stored in CSV, TSV, JSON, or plain text.
   - **Actual State:** `_collect_global_csv_links()` in `competition.py` solely inspects files ending in `.csv` or `.tsv`. Records in `.json` or `.txt` cannot be linked across hospitals and receive `null` patient IDs.

3. **Multi-Identifier Patient Linkage (ABHA, UHID, Phone, Relatives):**
   - **Requirement:** Match patients across hospitals using hospital identifiers, ABHA numbers, phone numbers, and relative corroboration.
   - **Actual State:** `cluster_validated_aadhaar()` only blocks and links records that possess a valid 12-digit Aadhaar number with a valid Verhoeff checksum. If two records share an ABHA ID or UHID without Aadhaar, they are never linked.

4. **Offline Wheel / Dependency Bundling:**
   - **Requirement:** The submission must install and run fully offline (`setup = "pip install -r requirements.txt"`).
   - **Actual State:** The repository contains no pre-downloaded wheels in a `vendor/` or `wheels/` directory. Running pip in an offline environment fails with `NewConnectionError`.

### 2.2 Category 2: Broken / Over-Aggressive Features

1. **Over-Aggressive JSON Quarantine:**
   - `competition.py` (lines 202–214) quarantines any JSON that contains keys like `"id"`, `"url"`, `"identifier"`, or numeric values with 6 or more digits. Almost all real-world healthcare JSON formats contain these keys and are thus rejected.
2. **Missing `rapidfuzz` Guard in Core Modules:**
   - `linkage.py` and `propagation.py` import `rapidfuzz` without a fallback, causing instant crash on environments where `rapidfuzz` is absent.
3. **Frontend Runtime Dependencies Missing:**
   - `frontend/node_modules` does not exist; running `npm run dev` or `npm run build` fails immediately.

### 2.3 Category 3: Documentation vs. Reality Discrepancies

| Documented Feature | Actual Code Reality | Impact |
|---|---|---|
| Celery + Redis + MinIO + Vault distributed microservices | Local SQLite / Postgres with in-process background tasks | Low (actually better for offline hackathon constraints) |
| Complete Firebase Authentication integration | Local JWT cookie sessions only; Firebase SDKs unconfigured | Medium (for web console demo) |
| 102 passing tests badge in README | 100 passing, 2 failing (due to missing OCR binary) on host | Low |
| Full FHIR R4 support advertised in README table | Hardcoded rejection in `competition.py` CLI | **CRITICAL (Judging failure)** |
