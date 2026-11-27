# Secret Wards Hackathon Compliance Matrix

**Challenge:** Track 3 — Secret Wards  
**Target Specification:** Official Problem Statement & Organizer Toolkit (`https://github.com/Reinforce-SST/Secret-Wards-ToolKit`)  
**Auditor:** Hackathon Technical Evaluator & Compliance Specialist  
**Evaluation Date:** 2026-11-27  

---

## 1. Mandatory Constraints Compliance

| Constraint | Requirement | Implementation Status | Evidence / Code Location | Gap & Risk Severity | Remediation |
|---|---|---|---|---|---|
| **Offline Operation** | No internet connection required during execution | **PARTIAL** | Core algorithms in `detection/`, `protect/`, `linkage.py` run locally without remote calls. | **P0 (BLOCKER)**: `setup = "pip install -r requirements.txt"` in `raksha.toml` requires internet access because Python wheels are not vendored. Host missing `rapidfuzz`. | Vendor offline wheels in `vendor/` or bundle self-contained dependencies. |
| **Hardware Budget** | $\le 2$ CPUs, $\le 4$ GB RAM, $\le 15$ min | **PASS (Estimated)** | Streaming parser; lightweight regex/gazetteer execution (~9 ms/doc); bounded RSS measured via `_rss_mb()` in `competition.py` (line 86-89). | **P2**: Peak memory stays well within 4 GB (< 500 MB). Python GIL and single-threaded regex conform to $\le 2$ CPU limit. | Ensure memory limits are enforced during bulk directory scans. |
| **No Generative LLMs** | No prohibited transformers or external generative APIs | **PASS** | `backend/pyproject.toml` and `main.py` do not load generative LLMs. TrOCR is restricted to optional handwriting pipeline and disabled in CLI. | None. Complies strictly with the "no generative LLMs" mandate. | Maintain deterministic rule-based and classical lookup pipelines. |
| **Deterministic Output** | Identical inputs + secret yield byte-identical results | **PASS** | HMAC-SHA256 derivation in `surrogates.py` and `competition.py`; stable sorting of file paths (`sorted(inp.rglob("*"))`) and dictionary keys (`sort_keys=True`). | None. Fully deterministic. | Retain deterministic key generation and sorting. |
| **Preserve Native Formats** | Output files match input format and schema | **FAIL (FHIR / JSON)** | CSV/TSV remain valid CSV/TSV (`_link_csv`). Plain text remains UTF-8. JSON structure checked via `_same_json_structure`. | **P0 (CRITICAL)**: FHIR R4 is unconditionally rejected (`competition.py:200`). Nested JSON with IDs or numeric values $\ge 6$ digits is rejected. | Implement native FHIR R4 and JSON de-identification without quarantining. |
| **No File Modifications** | Input files must remain strictly unmodified | **PASS** | Files are opened read-only (`path.read_bytes()`). Outputs are written strictly to `--output` directory. | None. Verified. | Maintain read-only input semantics. |
| **Safe Quarantine** | Unsupported or unsafe files must be quarantined, not skipped | **PASS** | `competition.py` catches exceptions and records `"status": "quarantined"` in `report.json` with safe reason codes. | None. Verified quarantine behavior. | Maintain safe reason mapping without leaking unscrubbed exceptions. |
| **No Sensitive Leaks** | No PII in logs, temporary files, reports, or error traces | **PASS** | `_safe_path()` hashes filenames with sensitive strings. `report.json` omits raw values. `logscrub.py` scrubs log output. | None. Passes static verification. | Retain sanitization of error logs and output metadata. |

---

## 2. Required Input Format Testing Matrix

| Format | Status | Parser Location | Observed Behavior | Hackathon Risk |
|---|---|---|---|---|
| **CSV** | **PASS** | `competition.py` / `structured.py` | Parsed via `csv.reader(strict=True)`. Headers validated against PII. Quarantined on header leak. | Low |
| **TSV** | **PASS** | `competition.py` / `structured.py` | Parsed with delimiter `\t`. Cells validated. | Low |
| **Plain Text (.txt)** | **PASS** | `competition.py` / `structured.py` | Parsed via `_decode()`, runs 11-layer detector + chat/context patterns. | Low |
| **UTF-8 with BOM** | **PASS** | `competition.py` (line 110) | `utf-8-sig` decoding strips BOM correctly. | Low |
| **UTF-16 (LE/BE)** | **PASS** | `competition.py` (line 108) | Decodes with `utf-16` on BOM `\xff\xfe` or `\xfe\xff`. | Low |
| **JSON** | **PARTIAL** | `competition.py` (line 191) | Basic JSON parsed; but keys like `id`, `url`, `identifier` trigger `json_identity_surface` quarantine. | **High** |
| **Nested JSON** | **FAIL** | `competition.py` (line 206) | Quarantines nested JSON if any numeric property $\ge 6$ digits or contains identity-like keys. | **High** |
| **FHIR R4** | **FAIL** | `competition.py` (line 199) | `if "resourceType" in value: raise ValueError("fhir_not_verified")`. Quarantines all FHIR resources. | **CRITICAL (Disqualification/Score 0 on FHIR)** |
| **Malformed Records** | **PASS** | `competition.py` (line 480) | Caught by `ValueError` / `csv.Error`, quarantined safely in `report.json`. | Low |
| **Unsupported Files (.xml, .bin)** | **PASS** | `competition.py` (line 386) | Suffix checked against `_SUPPORTED`; unsupported extensions quarantined immediately. | Low |

---

## 3. Multilingual PII & Identifier Detection Audit

| Identifier Category | Target Language | Engine Layer | Test Coverage & Evidence | Status |
|---|---|---|---|---|
| **Patient Names** | English, Hindi, Hinglish | `names.py`, `gazetteer.py`, `propagation.py` | Tested on Latin (`Asha Rao`), Devanagari (`राम शर्मा`), and variations (`Mohd Arif`, `Md. Arif`). | **PASS** |
| **Relative Names** | English, Hindi | `names.py` (`RELATIVE_LABEL`) | Correctly flags `S/o`, `W/o`, `D/o`, `C/o`, `पिता`, `माता`, `पुत्र`. | **PASS** |
| **Aadhaar Numbers** | Native digits, ASCII | `patterns.py` (`_aadhaar`), `validators.py` | 12 digits, first digit 2–9, verified using Verhoeff checksum algorithm. | **PASS** |
| **ABHA ID / Address** | English, Hindi | `patterns.py` (`_abha`), `fields.py` | 14-digit ABHA and `@abdm` virtual addresses detected. | **PASS** |
| **PAN Cards** | English | `patterns.py` (`_pan`) | Regex validated against 4th character entity type (`[ABCFGHLJPT]`). | **PASS** |
| **Phone Numbers** | 10-digit Indian (6-9) | `patterns.py` (`_phone`) | Detects `+91`, spaces, hyphens, and OCR digit repairs. | **PASS** |
| **Physical Addresses** | English, Hindi | `names.py` (`_ADDR_RX`), `gazetteer.py` | Matches labels (`पता`, `Address`, `r/o`) and state/city gazetteer words. | **PASS** |
| **MRN / UHID** | English, Hindi | `patterns.py`, `competition.py` | Catches `MRN:`, `UHID:`, `पंजीकरण सं.`, `आईपीडी सं.`. | **PASS** |
| **Context: C/O Ramesh vs C/O fever** | English | `names.py` (line 123) | `fever` recognized as clinical term via `clinical_terms.txt`, suppressed from name candidate. | **PASS** |
| **Context: Medication vs PII** | English, Hinglish | `clinical_terms.txt`, `_CLINICAL` | `Ramipril 5 mg`, `Dolo 650 BD`, `1-0-1`, `BP 150/90` preserved as clinical. | **PASS** |

---

## 4. Patient Linkage Compliance

| Linkage Scenario | Expected Behavior | Observed Behavior | Status | Severity |
|---|---|---|---|---|
| **Same patient, same Aadhaar + DOB, different CSVs** | Same pseudonym assigned | `cluster_validated_aadhaar()` assigns identical `PSN-<HMAC>` | **PASS** | - |
| **Same patient, minor name spelling variant** | Same pseudonym assigned | `rapidfuzz.fuzz.ratio >= 90` matches minor typos (e.g. `Anjali` vs `Anjaly`) | **PASS** | - |
| **Same patient, English vs Devanagari** | Same pseudonym assigned | `to_latin()` normalizes Indic scripts before comparison | **PASS** | - |
| **Conflicting DOB for same Aadhaar** | Do not merge; quarantine or null | Rejects entire block; assigns `None` (`patient: null`) | **PASS** | - |
| **Linkage in JSON or Plain Text** | Extract patient identities and link | `_collect_global_csv_links()` only inspects `.csv` / `.tsv` files. Text and JSON are omitted. | **FAIL** | **P1 (High)** |
| **Linkage without Aadhaar (MRN, ABHA, Phone)** | Match via secondary identifiers | Linkage function rejects records missing validated Aadhaar. Records with ABHA or MRN remain unlinked. | **FAIL** | **P1 (High)** |
| **Single-record patients (Singletons)** | Emit consistent pseudonym | Singletons are intentionally skipped (`len(block) < 2`), emitting `patient: null`. | **PARTIAL** | **P2** |

---

## 5. Official Output Contract Verification

```text
output/
├── sanitized/
│   └── (safe filenames, original directory structure)
├── report.json
└── records.jsonl
```

| Artifact | Specification | Verification Result | Status |
|---|---|---|---|
| `sanitized/` | Exact mirror of input directory, sanitized files | Preserves relative paths; hashes sensitive file stems with HMAC (`item-<hash>-<idx>.ext`). | **PASS** |
| `report.json` | Contains `files`, `counts`, `timing`, `resources`, `privacy_diagnostics` | Schema matches `raksha-report/1`. Contains `input_sha256`, `status`, `quarantined` reasons, `peak_rss_mb`. | **PASS** |
| `records.jsonl` | One JSON line per patient record: `{"file": str, "loc": str, "patient": str \| null}` | Indexing uses `row:N` for CSV/TSV, `doc` for text, `/path/i` for JSON. Pseudonyms match `PSN-<HEX>`. | **PASS** |
| **Contract Validator Outcome** | Official validator execution | Unverified locally because official test harness was not cloned in repository. | **UNVERIFIED** |
