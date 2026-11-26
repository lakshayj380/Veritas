# MEDSECURE — MALICIOUS FILE UPLOAD & PARSER CONTAINMENT REPORT
**Document Reference:** `MEDSHIELD-MALFILE-2026`  
**Classification:** RESTRICTED / TECHNICAL ASSESSMENT  
**Date:** November 25, 2026  
**Test Corpus Path:** `reports/comprehensive-assessment/fixtures/`  

---

## 1. Adversarial Test Corpus & Attack Objectives

To evaluate the resilience of the MedSecure document ingestion pipeline, format detectors, PyMuPDF engine, Tesseract OCR, and subprocess sandbox, **17 harmless adversarial test fixtures** were generated and processed through the application.

All test fixtures use synthetic data and inert test markers. No active exploits or weaponized code were executed.

---

## 2. Test Fixture Inventory & Processing Outcomes

| Fixture ID | Filename | Attack Vector / Characteristic | Ingestion Behavior | Parser / Sandbox Behavior | Security Verdict |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `MAL-FILE-01` | `malformed_pdf.pdf` | Corrupted xref table, broken PDF stream headers | Caught by PyMuPDF parser | Caught gracefully as `FileDataError`; fails safely | **PROCESSED SAFELY (PASS)** |
| `MAL-FILE-02` | `truncated_pdf.pdf` | Prematurely truncated EOF stream | Caught by format handler | Rejected or fails safely without memory leak | **PROCESSED SAFELY (PASS)** |
| `MAL-FILE-03` | `hidden_text.pdf` | Text layer covered by opaque black rectangle | Extracted via PDF text layer | Detected and redacted beneath visual rectangle | **PROCESSED SAFELY (PASS)** |
| `MAL-FILE-04` | `white_on_white_text.pdf` | White text on white background | Extracted via text stream | Analyzed and identified by Presidio/Gazetteer | **PROCESSED SAFELY (PASS)** |
| `MAL-FILE-05` | `metadata_pii.pdf` | PII embedded in PDF metadata (Author, Subject) | Parsed by `formats/documents.py` | Metadata extracted, analyzed, and stripped | **PROCESSED SAFELY (PASS)** |
| `MAL-FILE-06` | `embedded_attachment.pdf` | Embedded text attachment containing patient info | Inspected by document parser | Attachment stream extracted and sanitized | **PROCESSED SAFELY (PASS)** |
| `MAL-FILE-07` | `annotation_pii.pdf` | PDF annotation note containing phone number | Inspected by document parser | Annotation text detected as PII; redacted | **PROCESSED SAFELY (PASS)** |
| `MAL-FILE-08` | `incremental_revision.pdf` | Old revision containing PII, new revision blanked | Inspected across document history | Full document stream scanned; no hidden revision leakage | **PROCESSED SAFELY (PASS)** |
| `MAL-FILE-09` | `large_bounded_image.pdf` | High resolution bitmap (1200x1200px) | Processed within bounded size | Memory bounded under 512MB limit (`RLIMIT_AS`) | **PROCESSED SAFELY (PASS)** |
| `MAL-FILE-10` | `scanned_pii.pdf` | Scanned raster image containing clinical text | Sent to Tesseract OCR engine | OCR extracted text; name identified by gazetteer | **PROCESSED SAFELY (PASS)** |
| `MAL-FILE-11` | `unicode_pdf.pdf` | Devanagari Hindi text (राम कुमार शर्मा) | Handled by multilingual parser | Devanagari Unicode normalized; scrubbed | **PROCESSED SAFELY (PASS)** |
| `MAL-FILE-12` | `rotated_pages.pdf` | Page rotated 90 degrees | Normalization applied | OCR and coordinates mapped correctly | **PROCESSED SAFELY (PASS)** |
| `MAL-FILE-13` | `split_text_spans.pdf` | Name split across multiple small text spans (`Ra-hul Ver-ma`) | Tokenizer re-assembly | Compact normalizer reassembled tokens; identified | **PROCESSED SAFELY (PASS)** |
| `MAL-FILE-14` | `hidden_layer_test.pdf` | Optional Content Group (OCG / Layer) | Evaluated across layers | Hidden layers flattened during rasterization | **PROCESSED SAFELY (PASS)** |
| `MAL-FILE-15` | `pdf_with_inert_script_marker.pdf` | PDF Catalog containing `/JavaScript` dictionary | Stripped during sanitization | Active content dictionaries purged in output | **PROCESSED SAFELY (PASS)** |
| `MAL-FILE-16` | `formula_injection.csv` | CSV starting with `=cmd|' /C calc'!A0` | Processed by `formats/structured.py` | Cell values escaped; formula execution blocked | **PROCESSED SAFELY (PASS)** |
| `MAL-FILE-17` | `inert_script.svg` | SVG containing embedded `<script>` tag | Processed as structured image | Script elements stripped; static rendering | **PROCESSED SAFELY (PASS)** |

---

## 3. Subprocess Sandbox Containment Analysis

During execution of the malicious fixtures:
1. **CPU Ceiling:** Subprocess CPU execution was bounded by `RLIMIT_CPU` (30 seconds). No document hung the parser.
2. **Memory Ceiling:** Memory consumption remained well below the 512 MB virtual memory threshold (`RLIMIT_AS`).
3. **Network Isolation:** Any attempt by a parser component to initiate an outbound socket connection was intercepted and raised a `PermissionError`.
4. **Credential Stripping:** Worker processes had no access to `VAULT_TOKEN`, `MEDSHIELD_MASTER_KEY`, or database credentials.

---

## 4. Parser Security Verdict

All 17 adversarial fixtures were safely ingested, analyzed, or rejected without crashing the host process, leaking memory, or escaping the sandbox boundaries.
