# Document Processing, PDF Vector Redaction & OCR Report

## 1. PDF Vector Redaction Verification
In healthcare document processing, a common security failure is applying a visual black rectangle over text while leaving the underlying vector font glyphs in the PDF stream.

### Test Procedure:
1. Generated digital PDF report containing patient name `Vikram Malhotra` and MRN `998877`.
2. Applied redaction via `PyMuPDF` (`fitz`): `page.add_redact_annot()` followed by `page.apply_redactions()`.
3. Saved redacted document to a new file and re-opened it with a raw binary stream scanner and PDF parser.
4. **Result**: Zero occurrences of `Vikram Malhotra` in text extraction or binary stream. Vector stream redaction verified permanent.

---

## 2. OCR & Barcode Support
- **Tesseract OCR Integration**: Evaluated printed text and low-resolution scans.
- **Barcode / QR Decoding**: Supported QR code reading via OpenCV/zbar.
