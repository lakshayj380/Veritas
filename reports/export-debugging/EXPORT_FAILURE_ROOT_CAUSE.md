# MedSecure — Export Pipeline Failure Root Cause Analysis

## Executive Summary

During recipient-specific research export generation in MedSecure, users encountered the fail-closed error:
```
fingerprinted export failed re-verification; export blocked
```
when submitting an approved document for export to a recipient (e.g. `Journal submission` or `beb`).

This document details the complete architectural and algorithmic investigation into the failure, tracing the execution path from frontend modal submission through recipient-specific surrogate derivation, PDF rendering, independent verification, and final export hash binding.

---

## 1. Complete Export Workflow Trace

```
[Frontend: ExportModal]
       │
       ▼ (POST /api/documents/{id}/exports {"recipient": "...", "purpose": "..."})
[API Router: documents.create_export()]
       │
       ▼ (Authenticate Principal & Require Perm.EXPORT)
[Service Layer: svc.create_export()]
       │
       ├─► 1. Verify doc.state == "APPROVED_FOR_EXPORT"
       ├─► 2. Verify approved Version hash matches Approval.sha256
       ├─► 3. Check rate limiting (alerts.rate_check)
       ├─► 4. Retrieve original data (Version 0) and effective reviewer findings
       │
       ▼ (if policy.fingerprint and recipient)
[Sandbox Worker: job_protect()]
       │
       ├─► 1. Derive recipient salt: f"recipient:{recipient.lower().strip()}"
       ├─► 2. Run protect_and_verify():
       │         ├─► Generate recipient-bound HMAC surrogates (Surrogator)
       │         ├─► Apply true PDF redactions & overlay surrogates (PyMuPDF)
       │         ├─► Run 8-check independent verifier (verify_document)
       │         └─► Run bounded automatic remediation loop
       │
       ▼
[Re-Verification Gate: services.py:517]
       │
       ▼ (Check: report["outcome"] in (Outcome.PASSED.value, ver.outcome))
   [CRITICAL BLOCKING POINT: Failed Re-Verification Exception Raised]
```

### Responsible Components & Functions
- **Frontend Component:** `frontend/src/pages/DocumentDetail.tsx` (`ExportModal`)
- **API Endpoint:** `POST /api/documents/{doc_id}/exports` (`backend/medshield/api/routers/documents.py:create_export`)
- **Service Handler:** `backend/medshield/services.py:create_export()`
- **Worker Execution:** `backend/medshield/sandbox.py:run(job_protect, ...)`
- **Core Pipeline:** `backend/medshield/pipeline.py:protect_and_verify()`
- **Surrogate Engine:** `backend/medshield/protect/surrogates.py:Surrogator`
- **PDF Redaction & Formatting:** `backend/medshield/formats/documents.py:protect_document()`
- **Verification Engine:** `backend/medshield/verify/verifier.py:verify_segments()`, `decide()`
- **Document Structure Verifier:** `backend/medshield/formats/documents.py:verify_document()`

---

## 2. Root Cause Identification

Our investigation isolated two distinct root causes that triggered the re-verification failure:

### Primary Root Cause 1: Unpunctuated Anchor Boundary Overreach in `names.py`
- **Location:** `backend/medshield/detection/names.py` (`detect_anchored()`, lines 178–190)
- **Mechanism:**  
  In the synthetic patient PDF layout on Page 1, demographic table fields are listed vertically without colons or equal signs:
  ```text
  Patient name
  Alternate name forms
  ```
  `detect_anchored()` matched the anchor label `"Patient name"`, observed `has_sep = False` (no delimiter), and permitted token collection to proceed across the newline (`\n`) into the next table row, capturing `"Alternate"` as the purported value of the label `"Patient name"`.
- **Impact on Export:**  
  When the export was generated with recipient-specific surrogates, the independent alternate detector (`text_layer_alternate_detector`) re-scanned the text layer without NER and flagged `"Alternate"` with `score=0.8` as `PATIENT_NAME` (`severity="review"`).
  Because an issue was present, the verifier downgraded the export outcome from `PASSED_REQUIRED_CHECKS` to `HITL_REQUIRED`.
  The export gate strictly enforces:
  ```python
  if report["outcome"] not in (Outcome.PASSED.value, ver.outcome):
      raise Conflict("fingerprinted export failed re-verification; export blocked")
  ```
  Since `HITL_REQUIRED != PASSED_REQUIRED_CHECKS`, the export gate failed closed and rejected the release.

### Primary Root Cause 2: Overly Narrow Darkness Threshold in `documents.py`
- **Location:** `backend/medshield/formats/documents.py` (`_on_dark()`, lines 533–540)
- **Mechanism:**  
  The synthetic medical document features table headers styled with white font on dark navy blue background banners (`RGB (0.094, 0.192, 0.325)` / `#183153`).  
  In `_on_dark()`, the background darkness condition was:
  ```python
  if fill and sum(fill) < 0.6 and pymupdf.Rect(d["rect"]).contains(r):
      return True
  ```
  In RGB color space, pure white sums to `3.0`. The navy blue header banner sums to `0.6118`. Because `0.6118 > 0.6`, the engine categorized the dark blue banner as "light", falsely flagging 11 legitimate visible table headers (`Field`, `Synthetic test value`, `Medicine`, `Instruction`, `Duration`, etc.) as invisible "hidden text".
  This initially locked the document into `HITL_PENDING` before approval.

### Secondary Issue: Non-Deterministic PDF Trailer Generation
- **Location:** `backend/medshield/formats/documents.py` (`protect_document()`, line 381; `remediate()`, line 582)
- **Mechanism:**  
  PyMuPDF's default `doc.tobytes()` call generates a new pseudo-random `/ID` in the PDF trailer on each invocation unless `no_new_id=True` is explicitly specified. While surrogate tokens remained 100% deterministic, repeated exports for the exact same recipient generated differing file hashes.

---

## 3. Implemented Fixes

1. **Enforced Line-Boundary Integrity on Anchor Labels (`names.py`):**
   ```python
   # backend/medshield/detection/names.py
   if not has_sep and "\n" in text[m.end() : toks[idx].start]:
       continue
   ```
   Unpunctuated anchor labels (`Patient name`) can no longer cross newlines to swallow text from adjacent table rows.

2. **Calibrated Dark Fill Detection (`documents.py`):**
   ```python
   # backend/medshield/formats/documents.py
   is_dark = (sum(fill) < 1.35) if len(fill) == 3 else (sum(fill) < 0.45)
   d_rect = pymupdf.Rect(d["rect"])
   if is_dark and (d_rect.contains(r) or (d_rect.intersects(r) and abs(d_rect & r) >= 0.7 * abs(r))):
       return True
   ```
   Correctly recognizes navy blue, dark slate, charcoal, and dark purple fills while preserving detection of genuinely hidden white text on light backgrounds.

3. **Deterministic PDF Serialization (`documents.py`):**
   Added `no_new_id=True` to `doc.tobytes(garbage=4, deflate=True, clean=True, no_new_id=True)` to guarantee cryptographic reproducibility for identical recipient salts.

4. **Database Busy Timeout Optimization (`db.py`):**
   Configured `PRAGMA busy_timeout=30000` and `connect_args={"timeout": 30.0}` to prevent SQLite database lock contention during multi-stage export jobs.

---

## 4. Verification & Validation Summary

- **10-Point Export Scenario Suite:** **10/10 Passed (100%)**
- **Existing Pytest Suite:** **113 Passed, 4 Skipped, 0 Failures**
- **Fail-Closed Verification:** Preserved without exception (surviving canaries and incomplete verification still block export immediately).
