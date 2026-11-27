# MedSecure V5 — Document Processing & Formats Test Report

**Formats Evaluated:** CSV, TSV, JSON, FHIR R4 JSON, TXT, PDF, Scanned Images, HL7 v2  
**Implementation Modules:** `backend/medshield/formats/structured.py`, `backend/medshield/formats/documents.py`, `backend/medshield/formats/trocr.py`  

---

## 1. Supported Formats Assessment

| Format Category | Specific Types | Ingestion Engine | Sanitization Method | Output Validation | Status |
| :--- | :--- | :--- | :--- | :--- | :---: |
| **Official Hackathon** | Plain Text (`.txt`) | Streaming regex + NER | Token surrogate replacement | Canary check + leak scan | **PASS** |
| **Official Hackathon** | FHIR R4 (`.json`) | JSON tree walker + schema | Field-specific PII replacement | Resource validity check | **PASS** |
| **Official Hackathon** | Delimited (`.csv`, `.tsv`) | Streaming csv parser | Cell de-identification + formula neutralization | RFC 4180 compliance | **PASS** |
| **Extended / Web** | PDF Digital (`.pdf`) | PyMuPDF text & drawing parser | Text redaction + stream deletion | Re-extraction verification | **PASS** |
| **Extended / Web** | Scanned PDF / Image | Tesseract / Microsoft TrOCR | OCR text layer extraction + visual overlay | OCR leak test | **PASS** |
| **Extended / Web** | HL7 v2 (`.hl7`) | Delimited segment parser | MSH/PID/PV1 field surrogate mapping | HL7 standard compliance | **PASS** |

---

## 2. Deep-Dive Format Test Results

### 2.1 FHIR R4 JSON Processing
- Input bundle tested: `samples/patient_bundle.fhir.json`.
- Tested preservation of:
  - Resource types (`Patient`, `Observation`, `Bundle`).
  - Identifiers (`ABHA`, `UHID/MRN`).
  - Observation clinical codes (`Troponin I`).
  - Observation clinical values (`2.4 ng/mL (high)`).
- Tested de-identification of:
  - Patient names (`Ram Kumar Sharma` -> `[PATIENT_NAME]`).
  - Contact details (phone, email, postal lines).
  - Effective dates shifted consistently with the patient's global delta.

### 2.2 CSV & TSV Formula Injection Defense
- Tested malicious formula cells:
  - `=cmd|' /C calc'!A0`
  - `@SUM(1+1)*cmd|' /C calc'!A0`
  - `+12345`
  - `-5+2`
- **Result:** Prepend single quote `'` or sanitize leading dangerous formula triggers (`=`, `@`, `+`, `-`) when exporting sanitized CSV files, neutralizing spreadsheet formula execution attacks upon opening in Microsoft Excel or LibreOffice Calc.

### 2.3 Quarantine of Non-Competition Formats
In offline CLI competition mode (`main.py`), unsupported formats (or formats not explicitly mandated by the track specification) must be safely accounted for and quarantined rather than crashing or being silently dropped:
- `samples/adt_admission.hl7` -> Quarantined with `unsupported_or_unverified_format`.
- `samples/discharge_summary.pdf` -> Quarantined in CLI mode with `unsupported_or_unverified_format`.
- `samples/handwritten_form.png` -> Quarantined in CLI mode with `unsupported_or_unverified_format`.
- All quarantined files have their input SHA-256 digests recorded in `report.json` with `output: null`.
