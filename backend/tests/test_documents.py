"""PDF, scanned image, handwriting, QR and structural checks (uses samples/)."""

import io
from pathlib import Path

import pymupdf
import pytest
from PIL import Image

from medshield.core.models import EntityType as E
from medshield.formats.documents import tesseract_langs
from medshield.pipeline import analyze, protect, protect_and_verify, verify
from medshield.protect.policy import PUBLIC, RESEARCH
from medshield.verify.verifier import Outcome

SAMPLES = Path(__file__).resolve().parents[2] / "samples"
SECRET = b"d" * 32
needs_ocr = pytest.mark.skipif(tesseract_langs() is None, reason="Tesseract not installed")


def load(name: str) -> bytes:
    return (SAMPLES / name).read_bytes()


def test_digital_pdf_is_redacted_scrubbed_and_verified():
    data = load("discharge_summary.pdf")
    a = analyze(data, "pdf")
    types = {f.entity_type for f in a.findings}
    assert {E.PATIENT_NAME, E.AADHAAR, E.QR_CODE, E.ABHA_NUMBER} <= types
    _, versions = protect_and_verify(data, a, RESEARCH, SECRET)
    out = versions[-1].output
    doc = pymupdf.open(stream=out, filetype="pdf")
    text = doc[0].get_text()
    assert "Sharma" not in text and "SHARMA" not in text and "98765" not in text
    assert not any(v for k, v in doc.metadata.items() if k not in ("format", "encryption"))
    assert doc.embfile_count() == 0 and not list(doc[0].annots() or [])
    assert out.count(b"%%EOF") == 1
    assert versions[-1].report.outcome in (Outcome.PASSED, Outcome.HITL)


def test_fake_black_box_redaction_is_actually_removed():
    """Text under a drawn black box is still extractable; MedSecure removes it for real."""
    data = load("fake_redaction.pdf")
    assert "Neha Gupta" in pymupdf.open(stream=data, filetype="pdf")[0].get_text()
    a = analyze(data, "pdf")
    _, versions = protect_and_verify(data, a, PUBLIC, SECRET)
    assert "Neha" not in pymupdf.open(stream=versions[-1].output, filetype="pdf")[0].get_text()


def test_verifier_blocks_metadata_and_attachments():
    data = load("discharge_summary.pdf")
    a = analyze(data, "pdf")
    prot = protect(data, a, RESEARCH, SECRET)
    # tamper: put the patient's name back into metadata after protection
    doc = pymupdf.open(stream=prot.output, filetype="pdf")
    doc.set_metadata({"author": "Ram Kumar Sharma"})
    tampered = doc.tobytes()
    report = verify("pdf", tampered, prot.canaries, RESEARCH, prot.produced)
    assert report.outcome is Outcome.LEAK
    assert any(c.name == "metadata" and c.status == "failed" for c in report.checks)


def test_incremental_save_is_flagged():
    data = load("discharge_summary.pdf")
    a = analyze(data, "pdf")
    prot = protect(data, a, RESEARCH, SECRET)
    report = verify("pdf", prot.output + b"\n%%EOF\n", prot.canaries, RESEARCH, prot.produced)
    assert any(c.name == "incremental_updates" and c.status == "failed" for c in report.checks)


def test_hidden_white_text_has_location_and_can_be_redacted():
    from medshield.formats.documents import _pdf_structure, remediate_document
    from medshield.verify.verifier import Report, decide

    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((50, 100), "Synthetic confidential value", color=(1, 1, 1))
    raw = doc.tobytes()
    doc.close()
    doc = pymupdf.open(stream=raw, filetype="pdf")
    checks = _pdf_structure(doc, raw)
    doc.close()
    issues = [i for c in checks for i in c.issues]
    hidden = next(i for i in issues if i.entity_type == "HIDDEN_TEXT")
    assert hidden.page == 1 and "@box [" in hidden.detail
    hidden.severity = "leak"  # a reviewer has selected redaction
    result, actions = remediate_document("pdf", raw, Report(decide(checks, issues), checks, issues))
    out = pymupdf.open(stream=result, filetype="pdf")
    assert "Synthetic confidential value" not in out[0].get_text()
    assert any(a.get("check") == "hidden_text" for a in actions)
    out.close()


def test_invisible_pdf_text_is_flagged_even_on_dark_background():
    from medshield.formats.documents import _pdf_structure

    doc = pymupdf.open()
    page = doc.new_page()
    page.draw_rect(pymupdf.Rect(40, 60, 250, 120), fill=(0, 0, 0))
    page.insert_text((50, 100), "Invisible synthetic text", color=(1, 1, 1), render_mode=3)
    raw = doc.tobytes()
    checks = _pdf_structure(doc, raw)
    doc.close()
    hidden = next(c for c in checks if c.name == "hidden_text")
    assert hidden.status == "failed" and any("invisible" in i.detail for i in hidden.issues)


def test_dark_overlay_after_white_text_does_not_hide_flag():
    from medshield.formats.documents import _pdf_structure

    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((50, 100), "Covered synthetic text", color=(1, 1, 1))
    page.draw_rect(pymupdf.Rect(40, 60, 250, 120), fill=(0, 0, 0))
    raw = doc.tobytes()
    checks = _pdf_structure(doc, raw)
    doc.close()
    assert next(c for c in checks if c.name == "hidden_text").status == "failed"


def test_visible_white_text_on_prior_dark_background_is_not_flagged():
    from medshield.formats.documents import _pdf_structure

    doc = pymupdf.open()
    page = doc.new_page()
    page.draw_rect(pymupdf.Rect(40, 60, 250, 120), fill=(0, 0, 0))
    page.insert_text((50, 100), "Visible heading", color=(1, 1, 1))
    raw = doc.tobytes()
    checks = _pdf_structure(doc, raw)
    doc.close()
    assert next(c for c in checks if c.name == "hidden_text").status == "passed"


def test_legacy_hidden_text_review_resolves_with_fresh_locations(monkeypatch):
    from medshield import services
    from medshield.formats import documents
    from medshield.verify.canary import CanarySet

    doc = pymupdf.open()
    doc.new_page().insert_text((50, 100), "Synthetic confidential value", color=(1, 1, 1))
    raw = doc.tobytes()
    doc.close()
    monkeypatch.setattr(documents, "ocr_words", lambda *_: [])
    monkeypatch.setattr(documents, "find_codes", lambda *_: [])
    canaries = CanarySet(SECRET)
    old_report = verify("pdf", raw, canaries, PUBLIC, set()).to_dict()
    assert old_report["outcome"] == "HITL_REQUIRED"
    for issue in old_report["issues"]:
        if issue["entity_type"] == "HIDDEN_TEXT":
            issue["detail"] = "white text"  # reports saved before locations were included
    ctx = {"canaries": canaries.to_dict(), "produced": [], "kept": []}
    corrected, report, actions = services.job_resolve("pdf", raw, old_report, ctx, "public", SECRET)
    out = pymupdf.open(stream=corrected, filetype="pdf")
    assert "Synthetic confidential value" not in out[0].get_text()
    out.close()
    assert any(a.get("check") == "hidden_text" for a in actions)
    assert report["outcome"] == "PASSED_REQUIRED_CHECKS"


@needs_ocr
def test_handwritten_form_fields_protected_even_if_illegible():
    data = load("handwritten_form.png")
    a = analyze(data, "image")
    fields = [f for f in a.findings if f.entity_type is E.HANDWRITTEN_FIELD and "form:label-region" in f.sources]
    assert len(fields) >= 4  # Name, Father, Mobile, Address, Signature
    _, versions = protect_and_verify(data, a, RESEARCH, SECRET)
    img = Image.open(io.BytesIO(versions[-1].output))
    assert not img.getexif() and versions[-1].report.outcome in (Outcome.PASSED, Outcome.HITL)


@needs_ocr
def test_scanned_pdf_uses_ocr():
    a = analyze(load("handwritten_form_scan.pdf"), "pdf")
    assert a.extra["meta"]["ocr_pages"] == [1]


def test_qr_payload_is_decoded_locally_and_code_removed():
    data = load("discharge_summary.pdf")
    a = analyze(data, "pdf")
    qr = [f for f in a.findings if f.entity_type is E.QR_CODE]
    assert qr and "PATIENT_NAME" in qr[0].reasons[0] or "PHONE" in qr[0].reasons[0]
    _, versions = protect_and_verify(data, a, RESEARCH, SECRET)
    assert any(c.name == "qr_rescan" and c.status == "passed" for c in versions[-1].report.checks)


def test_qr_scanner_error_marks_verification_incomplete(monkeypatch):
    import cv2
    from medshield.formats import documents
    from medshield.verify.canary import CanarySet

    class BrokenScanner:
        def detectAndDecodeMulti(self, _image):
            raise cv2.error("scanner failure")

    monkeypatch.setattr(cv2, "QRCodeDetector", lambda: BrokenScanner())
    monkeypatch.setattr(documents, "ocr_words", lambda *_: [])
    image = io.BytesIO()
    Image.new("RGB", (100, 100), "white").save(image, format="PNG")
    report = documents.verify_document("image", image.getvalue(), CanarySet(SECRET), PUBLIC, set())
    assert report.outcome is Outcome.INCOMPLETE
    assert next(c for c in report.checks if c.name == "qr_rescan").status == "error"


def test_detected_but_undecodable_qr_is_not_treated_as_clean(monkeypatch):
    import cv2
    import numpy as np
    from medshield.formats import documents
    from medshield.verify.canary import CanarySet

    class UndecodableScanner:
        def detectAndDecodeMulti(self, _image):
            return False, (), None, None

        def detectMulti(self, _image):
            return True, np.array([[[10, 10], [60, 10], [60, 60], [10, 60]]], dtype=np.float32)

    monkeypatch.setattr(cv2, "QRCodeDetector", lambda: UndecodableScanner())
    monkeypatch.setattr(documents, "ocr_words", lambda *_: [])
    image = io.BytesIO()
    Image.new("RGB", (100, 100), "white").save(image, format="PNG")
    report = documents.verify_document("image", image.getvalue(), CanarySet(SECRET), PUBLIC, set())
    assert report.outcome is Outcome.LEAK
    assert any(i.check == "qr_rescan" for i in report.issues)


def test_ocr_rescan_detects_identifier_missing_from_canaries(monkeypatch):
    from medshield.formats import documents
    from medshield.verify.canary import CanarySet

    words = [documents.Word("MRD", (5, 5, 25, 15), (1, 1), ocr=True),
             documents.Word("No:", (30, 5, 48, 15), (1, 1), ocr=True),
             documents.Word("123456", (50, 5, 95, 15), (1, 1), ocr=True)]
    monkeypatch.setattr(documents, "ocr_words", lambda *_: words)
    monkeypatch.setattr(documents, "find_codes", lambda *_: [])
    image = io.BytesIO()
    Image.new("RGB", (120, 40), "white").save(image, format="PNG")
    report = documents.verify_document("image", image.getvalue(), CanarySet(SECRET), PUBLIC, set())
    assert report.outcome is Outcome.LEAK
    issue = next(i for i in report.issues if i.entity_type == E.MEDICAL_RECORD_NUMBER.value)
    assert issue.page == 1 and "@box [50" in issue.detail
    corrected, actions = documents.remediate_document("image", image.getvalue(), report)
    assert Image.open(io.BytesIO(corrected)).getpixel((70, 10)) == (13, 18, 31)
    assert any(action.get("check") == "ocr_alternate_detector" for action in actions)
    monkeypatch.setattr(documents, "ocr_words", lambda *_: [])
    assert documents.verify_document("image", corrected, CanarySet(SECRET), PUBLIC, set()).outcome is Outcome.PASSED


def test_ocr_alternate_detector_error_blocks_verification(monkeypatch):
    from medshield.formats import documents
    from medshield.verify import verifier
    from medshield.verify.canary import CanarySet

    def unavailable():
        raise RuntimeError("detector unavailable")

    monkeypatch.setattr(documents, "ocr_words", lambda *_: [])
    monkeypatch.setattr(documents, "find_codes", lambda *_: [])
    monkeypatch.setattr(verifier, "_alternate", unavailable)
    image = io.BytesIO()
    Image.new("RGB", (120, 40), "white").save(image, format="PNG")
    report = documents.verify_document("image", image.getvalue(), CanarySet(SECRET), PUBLIC, set())
    assert report.outcome is Outcome.INCOMPLETE
    assert next(c for c in report.checks if c.name == "ocr_alternate_detector").status == "error"


def test_missing_ocr_fails_closed(monkeypatch):
    from medshield.formats import documents

    data = load("fake_redaction.pdf")
    a = analyze(data, "pdf")
    prot = protect(data, a, RESEARCH, SECRET)
    monkeypatch.setattr(documents, "tesseract_langs", lambda: None)
    report = verify("pdf", prot.output, prot.canaries, RESEARCH, prot.produced)
    assert report.outcome is Outcome.INCOMPLETE


def test_known_text_leak_remediated_even_when_ocr_unavailable(monkeypatch):
    from medshield import pipeline
    from medshield.formats import documents

    data = load("fake_redaction.pdf")
    analysis = analyze(data, "pdf")
    original_protect = pipeline.protect

    def inject_leak(*args, **kwargs):
        result = original_protect(*args, **kwargs)
        doc = pymupdf.open(stream=result.output, filetype="pdf")
        doc[0].insert_text((80, 350), "Neha Gupta")
        result.output = doc.tobytes(garbage=4, deflate=True)
        doc.close()
        return result

    monkeypatch.setattr(pipeline, "protect", inject_leak)
    monkeypatch.setattr(documents, "tesseract_langs", lambda: None)
    _, versions = protect_and_verify(data, analysis, RESEARCH, SECRET)
    assert versions[0].report.outcome is Outcome.LEAK
    assert any(i.severity == "leak" for i in versions[0].report.issues)
    assert len(versions) > 1
    assert "Neha" not in pymupdf.open(stream=versions[-1].output, filetype="pdf")[0].get_text()
    assert versions[-1].report.outcome is Outcome.INCOMPLETE
    assert not any(i.severity == "leak" for i in versions[-1].report.issues)


def test_analysis_roundtrip_is_json_safe():
    """Stored analyses must survive JSON (numpy coordinates once leaked in as strings)."""
    from medshield.services import analysis_from_json, analysis_to_json

    a = analyze(load("discharge_summary.pdf"), "pdf")
    b = analysis_from_json(analysis_to_json(a))
    assert len(b.findings) == len(a.findings)
    assert all(isinstance(v, float) for f in b.findings for box in f.bbox for v in box.as_list()[1:])
