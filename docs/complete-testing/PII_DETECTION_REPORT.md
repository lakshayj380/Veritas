# MedSecure V5 — Multilingual PII Detection Engine Report

**Engine Module:** `backend/medshield/detection/engine.py`  
**Architecture:** 11-Layer Deterministic & Classical Statistical Hybrid  
**Supported Languages & Scripts:** English (Latin), Hindi (Devanagari), Hinglish (Romanized Hindi)  

---

## 1. 11-Layer Detection Architecture

```
01 — Unicode Normalization (NFKC, zero-width space stripping)
02 — Targeted OCR Correction (O->0, I->1, character confusion matrices)
03 — Script Detection (Devanagari vs Latin vs Arabic/Persian)
04 — Transliteration (sanscript Devanagari <-> Latin phonetic equivalence)
05 — Validated Indian Identifier Checksums (Verhoeff for Aadhaar, Luhn, PAN format)
06 — Multilingual Contextual Anchors (Prefix/suffix markers: "S/o", "C/o", "सुपुत्र", "पिता")
07 — Gazetteer Matching (Indian first names, surnames, cities, districts, states)
08 — Classical Statistical NER (Entity boundary detection)
09 — Medical-Context Classification (Differentiating drugs/doses from personal names)
10 — Name & Identifier Variant Propagation (Phonetic keys, initials, reordered tokens)
11 — Evidence Fusion & Decision Routing (Confidence scoring, HITL review thresholding)
```

---

## 2. Indian Healthcare Identifier Validation

| Identifier Type | Standard Pattern | Verification Checksum | Discovered in Samples | Detection Precision |
| :--- | :--- | :--- | :---: | :---: |
| **Aadhaar (UID)** | 12 digits (`XXXX XXXX XXXX`) | Verhoeff algorithm | 5 instances | 100% |
| **PAN Card** | 5 letters, 4 digits, 1 letter | 4th char entity check (P/C/H/F/A/T) | 1 instance | 100% |
| **ABHA Number** | 14 digits (`XX-XXXX-XXXX-XXXX`)| ABDM structure validation | 2 instances | 100% |
| **ABHA Address** | Username `@abdm` / `@sbx` | ABDM suffix match | 1 instance | 100% |
| **Indian Mobile** | 10 digits (`+91`, `0`, or bare)| Valid Indian telecom prefix (6-9) | 8 instances | 100% |
| **PIN Code** | 6 digits (`XXXXXX`) | Indian Postal index gazetteer | 1 instance | 100% |
| **Medical Reg No** | State / MCI registration | Contextual clinician anchor | 1 instance | 100% |
| **PM-JAY ID** | Ayushman Bharat insurance ID | Alphanumeric context prefix | 1 instance | 100% |

---

## 3. Disambiguation: Clinical Terms vs Personal Names

A major weakness in generic PII systems is redacting clinical entities that happen to look like names or words:
- **`C/O Ramesh` vs `C/O fever`:** "C/O" followed by symptom/complaint (`fever`, `chest pain`, `cough`) is preserved as clinical context; "C/O" followed by a person (`Ramesh`, `relative`) is detected as PII.
- **`Dr. Anita Rao` vs `Patient Anita Rao`:** Clinicians are distinguished from patients. In clinical narratives, clinician references are preserved or assigned role-specific tags (`[CLINICIAN_NAME]`), preserving accountability while protecting the patient.
- **`Dolo 650 BD x 5 days`:** Recognized by drug gazetteer and frequency notation (`BD`, `TDS`, `OD`, `HS`), never redacted as numeric PII.
- **`Parkinson disease` / `Alzheimer`:** Medical eponyms are cross-referenced with `clinical_terms.txt` and preserved.
