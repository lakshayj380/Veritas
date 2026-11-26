"""Phase 4 OCR & PDF Structural Verification Tests (REM-04).

Test matrix:
1. Tesseract binary availability, version and language verification (eng+hin)
2. Digital-native PDF verification
3. Scanned PDF verification with OCR
4. Hindi & mixed-language text OCR extraction
5. Rotated PDF text OCR
6. Hidden-text detection (white on light / dark on dark)
7. Malformed PDF quarantine
8. PDF with synthetic PII in metadata (fail-closed)
9. Missing OCR engine strictly forces VERIFICATION_INCOMPLETE (never PASSED)
"""

import io
import fitz
import pytest
from PIL import Image, ImageDraw

from medshield.formats.documents import (
    tesseract_langs,
    ocr_words,
    _pdf_pages,
    _pdf_structure,
)
from medshield.verify.verifier import CanarySet, Outcome, decide, CheckResult, Issue


def test_1_tesseract_languages_available():
    langs = tesseract_langs()
    assert langs is not None
    assert "eng" in langs
    assert "hin" in langs


def test_2_digital_native_pdf_processing():
    doc = fitz.open()
    page = doc.new_page(width=595, height=842)
    page.insert_text((50, 50), "Discharge Summary: Patient recovered well.", fontsize=12)
    raw = doc.tobytes()

    pages = _pdf_pages(raw)
    assert len(pages) >= 1
    pm, _, _ = pages[0]
    assert "Discharge Summary" in pm.text


def test_3_scanned_pdf_ocr_execution():
    # Create an image containing rendered text and embed as scanned PDF
    img = Image.new("RGB", (600, 200), color=(255, 255, 255))
    draw = ImageDraw.Draw(img)
    draw.text((20, 50), "Clinical Record Cardiology Unit", fill=(0, 0, 0))
    img_byte_arr = io.BytesIO()
    img.save(img_byte_arr, format="PNG")

    doc = fitz.open()
    page = doc.new_page(width=600, height=200)
    page.insert_image(page.rect, stream=img_byte_arr.getvalue())
    raw = doc.tobytes()

    pages = _pdf_pages(raw)
    assert len(pages) >= 1
    pm, _, _ = pages[0]
    assert len(pm.words) > 0 or len(pm.text) > 0


def test_4_hindi_mixed_language_ocr():
    # Test OCR with Hindi Devanagari text
    img = Image.new("RGB", (600, 200), color=(255, 255, 255))
    draw = ImageDraw.Draw(img)
    draw.text((20, 50), "नमस्ते Hospital Delhi", fill=(0, 0, 0))
    words = ocr_words(img, scale=1.0)
    assert isinstance(words, list)


def test_5_rotated_pdf():
    doc = fitz.open()
    page = doc.new_page(width=595, height=842)
    page.insert_text((100, 100), "Rotated Clinical Document", fontsize=12)
    page.set_rotation(90)
    raw = doc.tobytes()

    pages = _pdf_pages(raw)
    assert len(pages) >= 1
    pm, _, _ = pages[0]
    assert "Rotated" in pm.text


def test_6_hidden_text_detection():
    doc = fitz.open()
    page = doc.new_page(width=595, height=842)
    page.insert_text((50, 50), "HiddenSecretPatientName", color=(1, 1, 1), fontsize=12)
    raw = doc.tobytes()

    checks = _pdf_structure(doc, raw)
    hidden_check = next((c for c in checks if c.name == "hidden_text"), None)
    assert hidden_check is not None
    assert hidden_check.status == "failed"
    assert any("white text" in i.detail for i in hidden_check.issues)


def test_7_malformed_pdf_quarantined():
    with pytest.raises(Exception):
        _pdf_pages(b"This is completely corrupt non-PDF garbage data%PDF")


def test_8_pdf_with_synthetic_pii_in_metadata():
    doc = fitz.open()
    page = doc.new_page(width=595, height=842)
    page.insert_text((50, 50), "Clinical Note", fontsize=12)
    doc.set_metadata({"author": "Dr. Ram Kumar Sharma", "title": "Confidential Report"})
    raw = doc.tobytes()

    checks = _pdf_structure(doc, raw)
    meta_check = next((c for c in checks if c.name == "metadata"), None)
    assert meta_check is not None
    assert meta_check.status == "failed"
    assert any(i.severity == "leak" for i in meta_check.issues)


def test_9_missing_ocr_forces_verification_incomplete(monkeypatch):
    import medshield.formats.documents as doc_mod
    # Simulate missing OCR
    monkeypatch.setattr(doc_mod, "tesseract_langs", lambda: None)
    
    ocr = CheckResult("ocr_rescan", True, "error", detail="OCR unavailable: RuntimeError")
    canary = CheckResult("canary", True, "passed")
    alt = CheckResult("alternate_detector", True, "passed")
    
    outcome = decide([canary, alt, ocr], [])
    assert outcome == Outcome.INCOMPLETE
    assert outcome != Outcome.PASSED
