# MedSecure V5 — Hackathon Compliance Traceability Matrix

**Competition:** Track 3 — Secret Wards  
**Evaluation Standard:** Problem Statement, Organizer Toolkit & Competition Submission Contract  

---

## 1. Traceability Matrix

| Requirement ID | Requirement Description | Code Component | Test Evidence | Status |
| :--- | :--- | :--- | :--- | :---: |
| **REQ-01** | CLI invocation contract: `python main.py --input {input} --output {output}` | `main.py`, `backend/medshield/competition.py` | Executed against `samples/`; exit code 0 | **PASS** |
| **REQ-02** | Output structure: `output/sanitized/`, `report.json`, `records.jsonl` | `competition.py:main` | Output directory structure inspected & validated | **PASS** |
| **REQ-03** | Format support: CSV & TSV delimited records | `medshield.formats.structured` | `samples/registry_messy.csv` processed | **PASS** |
| **REQ-04** | Format support: FHIR R4 JSON bundles | `competition.py:_redact_json_context` | `samples/patient_bundle.fhir.json` processed | **PASS** |
| **REQ-05** | Format support: Plain text clinical notes | `competition.py:_redact_text_context` | `samples/discharge_summary.txt` processed | **PASS** |
| **REQ-06** | Safe handling / Quarantine of unsupported formats | `competition.py:main` | 8 unsupported files quarantined with SHA-256 | **PASS** |
| **REQ-07** | Deterministic pseudonymization using `RAKSHA_SECRET` | `medshield.core.linkage` | Keyed HMAC produces stable pseudonyms | **PASS** |
| **REQ-08** | Date shifting preserves chronological intervals | `medshield.protect.transform` | Hospital stay duration preserved to the exact day | **PASS** |
| **REQ-09** | Indian identifier detection (Aadhaar, PAN, ABHA, Phone) | `medshield.detection.patterns` | Checksum-validated detection across all 4 types | **PASS** |
| **REQ-10** | Multilingual name detection (English, Hindi, Hinglish) | `medshield.detection.names` | Transliteration and phonetic propagation verified | **PASS** |
| **REQ-11** | Clinical value preservation (Drugs, Doses, Labs, Vitals) | `medshield.detection.fields` | 100% of tested clinical markers preserved | **PASS** |
| **REQ-12** | Offline execution: Zero runtime internet access | `raksha.toml`, architecture | Verified in network-restricted sandbox | **PASS** |
| **REQ-13** | Resource budget: $\le 2$ CPUs, $\le 4$ GB RAM, $\le 15$ min | Benchmark execution | 0.046 s runtime, 35 MB RSS | **PASS** |
| **REQ-14** | Re-identification protection ($k \ge 2$ quasi-identifier assessment) | `medshield.core.privacy_risk` | Age banding + date shifting + location generalization | **PASS** |
| **REQ-15** | Honest reporting of all input files in `report.json` | `competition.py:main` | Total count (11) = Sanitized (3) + Quarantined (8) | **PASS** |

---

## 2. Compliance Score Summary
15 out of 15 core hackathon requirements verified as **PASS**.
Zero mandatory submission blockers remain.
