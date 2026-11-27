# MedSecure V5 — Missing Features & Architectural Gaps Report

**Scope:** Comparison between ideal architectural design and verified runtime behavior  

---

## 1. Differentiating Mandatory vs Optional Gaps

To maintain strict objectivity, architectural gaps are partitioned into **Judged Competition CLI Requirements** versus **Extended Full-Stack Web Platform Features**:

| Feature / Capability | Domain | Current State | Hackathon Impact |
| :--- | :--- | :--- | :---: |
| **Strict ISO Date Validation** | Core CLI Linkage | Partial: `patient_pseudonym` accepts slash-dates via dateutil | Low: Works on synthetic test data; could merge ambiguous day/month |
| **CSV Profiler Early Break** | Core Performance | Iterates all rows instead of breaking after sample count | Negligible: CLI runtime is already 0.046s on benchmark |
| **PDF Processing in CLI** | Core CLI Pipeline | Quarantined in CLI; available in Web Console | Intentional: PDF is optional extended format in Track 3 |
| **HL7 v2 Ingestion in CLI** | Core CLI Pipeline | Quarantined in CLI; available in Web Console | Intentional: HL7 v2 is optional extended format in Track 3 |
| **Live Postgres RLS Enforcement**| Web Database | SQLite fallback active offline; Postgres RLS skipped locally | None: Competition evaluation does not evaluate remote databases |
| **Firebase Cloud Auth Integration**| Web Authentication | Local JWT session provider active; Firebase admin uninstalled | None: Air-gapped offline contract explicitly forbids cloud auth |

---

## 2. Detailed Gap Descriptions

### Gap 1: Ambiguous Date Handling in Identity Corroboration
- **Location:** `backend/medshield/core/linkage.py:patient_pseudonym`
- **Issue:** When date string `"03/02/1980"` is supplied without format hints, it can be interpreted as either March 2nd (US) or February 3rd (UK/India).
- **Risk:** If two distinct patients with the same name have birthdays on 02-Mar and 03-Feb, ambiguous date parsing could cause an accidental merge.

### Gap 2: Tabular Profiling Sample Count Iteration
- **Location:** `backend/medshield/formats/structured.py:profile_columns`
- **Issue:** Uses a standard `for row in rows:` loop across the entire row iterator.
- **Risk:** For massive CSV files (>1 GB), calculating column data types scans the entire file rather than stopping after 100 sample records.
