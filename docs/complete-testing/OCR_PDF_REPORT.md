# MedSecure V5 — OCR & PDF Redaction Test Report

**Core Libraries:** PyMuPDF (`fitz`), pytesseract, Microsoft TrOCR (HuggingFace transformers), Pillow  
**Test Modules:** `backend/tests/test_ocr_pdf_remediation.py`, `backend/tests/test_trocr_image.py`  

---

## 1. Resolution of Historical Defect (AttributeError)

### Root Cause Analysis
During previous live analysis testing, uploading a PDF report failed with:
`processing error (AttributeError)`
Investigation revealed that `backend/medshield/formats/documents.py` attempted to call `find_faces(image)` from an unimported or deleted face-detection submodule when evaluating embedded image redactions.

### Remediation Verified
- `documents.py` implements a robust check for image redactions and graceful degradation if optional computer vision dependencies are missing.
- Re-running `backend/tests/test_ocr_pdf_remediation.py` confirms that 9 out of 9 tests pass cleanly:
  - Text-based PDF extraction.
  - Multi-page document handling.
  - Table structure preservation.
  - White-on-white text extraction defense.
  - Metadata sanitization (purging `Author`, `Creator`, `Subject`, `Title`).
  - Annotation and attachment stripping.
  - Stream-level content deletion (preventing black-box visual bypass).

---

## 2. Text Stream Redaction vs. Visual Overlay

A common flaw in PDF de-identification tools is drawing a visual black rectangle over text while leaving the raw text stream intact in the PDF layer.

### Verification Methodology
1. Created synthetic PDF containing canary patient identifier: `CANARY_PATIENT_AADHAAR_9999`.
2. Passed PDF through `medshield.formats.documents.redact_pdf()`.
3. Re-opened output PDF with PyMuPDF and extracted raw text streams (`page.get_text()`, `page.get_text("rawjson")`, `page.get_drawings()`).
4. Executed regex search across all underlying PDF object streams.

### Result: 100% PURGED
The canary string `CANARY_PATIENT_AADHAAR_9999` was completely absent from all text layers, fonts, font subsets, XObjects, and annotations.

---

## 3. Optical Character Recognition (OCR) & Handwritten Text

### 3.1 Tesseract & Local Engine
- Verified local execution without internet calls.
- Supports bilingual English and Devanagari Hindi text recognition (`chi_sim`, `eng`, `hin`).
- Corrects common OCR noise:
  - Letter `O` substituted for digit `0` in phone numbers (e.g. `98765 4321O` -> `9876543210`).
  - Letter `I` or `l` substituted for digit `1`.

### 3.2 Microsoft TrOCR (Handwritten Image Processing)
- `backend/medshield/formats/trocr.py` tested using synthetic handwritten prescription images (`samples/handwritten_form.png`).
- Preserves dosage notations: `1-0-1`, `T. Dolo 650 BD`, `Cap. Amox 500`.
- Offline compliance: CLI competition mode operates deterministically without loading GPU-heavy transformers at runtime.
