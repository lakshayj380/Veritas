# Detection engine

`backend/medshield/detection/engine.py`. Eleven deterministic layers, with no generative model. Every finding records which layers produced it and a human-readable reason, so reviewers and auditors can see *why*.

| # | Layer | What it does |
|---|---|---|
| 1 | Normalise | Unicode NFKC, zero-width removal, unified dashes and quotes, **Indic digits → ASCII**, with an exact offset map back to the source so redaction lands on the right characters |
| 2 | OCR repair | Inside digit-dominated tokens only: `O→0`, `l/I→1`, `S→5`, `B→8`, `Z→2`. `98765 4321O` is caught; `Solo` is untouched |
| 3 | Script | Per-token Unicode block detection across Devanagari, Bengali, Gurmukhi, Gujarati, Odia, Tamil, Telugu, Kannada and Malayalam |
| 4 | Transliterate | Indic tokens → Latin match keys (ITRANS), so `राम शर्मा` and `Ram Sharma` compare equal |
| 5 | Validated patterns | Regex plus structure checks (table below); numbers may be split by spaces, dashes or a line break |
| 6 | Label anchors | Multilingual key–value labels: `Patient Name`, `Pt`, `Naam`, `नाम`, `रोगी का नाम`, `S/o`, `W/o`, `D/o`, `B/o`, `पिता`, `बेटा`, `Address`, `पता`… |
| 7 | Gazetteer | Indian first names and surnames with an **Indic phonetic key**, plus honorifics (`Shri`, `Smt`, `Kumari`, `Late`) and suffixes (`ji`, `जी`, `garu`) |
| 8 | NER (optional) | spaCy `en_core_web_sm` PERSON, trimmed of clinical words and Hinglish function words; a *discriminative* model, not generative |
| 9 | Context | Clinical lexicon (Parkinson, Addison, drug names) blocks false names; `Dr.` re-types to clinician; age appositions (`Tsering Sangma, a 36-year-old…`) |
| 10 | Propagation | Every confirmed name is swept across the record in all its variants (below) |
| 11 | Fusion | Overlaps merged privacy-first (union spans, noisy-OR scores); routed **auto ≥ 0.85**, **review 0.50–0.85**, **suggest < 0.50** |

## Propagation: the answer to "different order"

A single confident anchor, such as `Patient Name: Ram Kumar Sharma`, a FHIR `name.family`, or an HL7 `PID-5`, defines a canonical token set `{ram, kumar, sharma}`. The engine then walks every token run in the record and matches each token against the *set*, not a sequence:

| Mention | Matched as |
|---|---|
| `SHARMA, RAM K.` | 2 full tokens + 1 initial, any order |
| `Sharma Ram` | 2 full tokens |
| `R.K.S.` / `RKS` | all initials (also the rotated, surname-first order) |
| `Mr Sharma` / `Ram ji` | 1 token + honorific or suffix context |
| `राम शर्मा` | transliteration key match |
| `Shrama` (OCR) | transposition-tolerant similarity (OSA ≥ 0.8) on the Latin key |
| `Sharmaa`, `Laxmi` / `Lakshmi`, `Mohammed` / `Muhammad` | phonetic key match |

**Guards.** A lone first name without context is sent to review, not auto-redacted. If a clinician shares the patient's surname (`Dr. Sharma`), the engine does not guess: the span is routed to a reviewer with that reason.

Fake replacements follow the same mapping token by token, so `Ram Kumar Sharma`, `SHARMA, RAM K.`, `R.K.S.` and `राम शर्मा` become one consistent fake identity (for example `Anirudh Shreya Chaturvedi`, `CHATURVEDI, ANIRUDH S.`, `A.S.C.`, `अनिरुद्ध चतुर्वेदी`).

## Identifier catalogue

| Identifier | Recognition | Validation / context |
|---|---|---|
| Aadhaar | 12 digits, separators or line break allowed | first digit 2–9 and **Verhoeff** checksum; with an `Aadhaar/UID/आधार` label a failed checksum still goes to review |
| Masked Aadhaar | `XXXX XXXX 1234` | last four digits still identify |
| Aadhaar VID | 16 digits | Verhoeff |
| PAN | `AAAPA9999A` | 4th character holder type; 5th character cross-checked against the patient's surname initial |
| ABHA number | `XX-XXXX-XXXX-XXXX` or 14 digits with context | |
| ABHA address | `name@abdm` / `@sbx` / `@ndhm` | |
| Mobile / landline | `+91`, `0`, spaced, dashed, split | 10 digits starting 6–9; STD landlines with context |
| Voter ID (EPIC), driving licence, passport, vehicle | Format + state-code / year validation | passport requires context |
| UHID / MRN / IPD / OPD / Reg. No. | label patterns, plus unlabelled `INST/2024/12345` structure | tenant-defined patterns supported |
| Insurance / PM-JAY / CGHS / TPA | label patterns | |
| Council registration | `MCI/NMC/DMC… Reg No` | typed as clinician ID (policy decides) |
| Bank account, IFSC, UPI | context + format | |
| Dates and DOB | numeric, ISO, `12-Mar-24`, `March 12, 2024`, Hindi months | DOB label applies to the next date in the clause |
| Age | `54/M`, `Age: 54`, `umar 54 saal`, `उम्र 54 वर्ष`, `54-year-old` | over 89 flagged as identifying |
| Address | label value (multi-line), or line structure (house / locality / place / PIN) | names inside addresses (`Indira Nagar`) are not people |
| PIN | 6 digits | only with PIN or address context |
| Email, URL, IP | standard | URLs are never fetched |
| QR / Data Matrix | detected and **decoded locally** | payload runs through the engine; undecodable codes go to review |
| Faces | OpenCV cascade inside embedded images | |
| Handwritten fields | region beside a printed label | see below |

All 18 HIPAA Safe Harbor categories are covered by at least one row; see [compliance.md](compliance.md).

## Structured inputs: any order, lying headers

- **CSV / Excel:** every column is *profiled*. Up to 50 values are sampled, each analysed alone, and the entity type covering most of most values wins the vote. `col_3` full of names becomes `PATIENT_NAME`; `ref` full of Verhoeff-valid numbers becomes `AADHAAR`; a `Diagnosis` column stays clinical. Each row is one record, so a name in a `notes` column is propagated from the name column. Split `First Name` / `Last Name` columns are combined into one canonical name.
- **JSON / FHIR R4:** every leaf is a segment with its path. FHIR paths carry meaning (`Patient.name.family`, `telecom.value` by `system`, `identifier.value` by `system` for ABHA/Aadhaar, `address.postalCode`, `contact.name` → relative). The narrative `text.div` is scanned as free text. Output stays valid FHIR.
- **HL7 v2:** field-aware (`PID-3`, `PID-5` `FAMILY^GIVEN`, `PID-7`, `PID-11`, `PID-13`, `NK1-2`, `PV1-7`…), with `OBX-5` / `NTE-3` free text scanned. Separators are preserved.

## Handwriting and scans

Handwriting is **protected, not trusted**:

1. OCR (Tesseract `eng+hin`) reads the *printed* labels reliably: `Name`, `Father`, `Mobile`, `Address`, `Signature`, `नाम`, `पता`, `मोबाइल`.
2. The region to the right of each sensitive label, up to the next label or the page edge, is protected **whether or not the ink is legible**.
3. Whatever is legible also flows through the full engine (digits are validated as phones or Aadhaar).
4. Low-confidence ink elsewhere (margin scribbles) becomes a review item. It is never silently passed.

Measured honestly: neat block capitals and digits read well; cursive is protected by region, not read. On scanned PDFs, redaction removes the image pixels, not just a box drawn on top.

## Languages: honest scope

| Capability | English | Hindi / Hinglish | Other Indic scripts |
|---|---|---|---|
| IDs, phones, dates (incl. native digits) | strong | strong | strong |
| Labelled names | strong | strong | good (labels in Devanagari; others via script + gazetteer) |
| Unlabelled names in prose | good | good (gazetteer + transliteration) | partial, so they go to review |
| Handwriting | protected by label region | protected by label region | protected by label region |

## Configuration

`EngineConfig` toggles layers and thresholds. `EngineConfig.alternate()` is the verifier's deliberately different configuration (no NER, no propagation, lower thresholds). Tenants can add identifier patterns:

```python
DetectionEngine(EngineConfig(custom_patterns=[("MEDICAL_RECORD_NUMBER", r"\bKGMU-\d{6}\b", 0.95)]))
```
