"""Image-only routing and fail-closed behavior; no model download is performed."""
from types import SimpleNamespace
import io
from pathlib import Path

import pytest
from PIL import Image, ImageDraw, ImageFont
from fastapi.testclient import TestClient

from medshield.core.models import ReviewStatus, Route
from medshield.detection.engine import DetectionEngine
from medshield.formats import documents, trocr
from medshield.pipeline import detect_kind


@pytest.fixture
def isolated_api_database(tmp_path, monkeypatch):
    from medshield.config import settings
    from medshield.security.keys import provider
    from medshield.storage.db import reset_engine_for_tests

    reset_engine_for_tests()
    provider.cache_clear()
    with monkeypatch.context() as env:
        env.setenv("MEDSHIELD_DATA_DIR", str(tmp_path))
        env.setenv("MEDSHIELD_DATABASE_PROFILE", "local_offline")
        env.setenv("MEDSHIELD_DATABASE_URL", "sqlite:///" + (tmp_path / "api.db").as_posix())
        env.setenv("MEDSHIELD_TROCR_MODEL_DIR", "")
        settings.cache_clear()
        try:
            yield
        finally:
            reset_engine_for_tests()
            provider.cache_clear()
    settings.cache_clear()


def test_existing_content_routing_does_not_select_image_for_pdf_or_csv():
    assert detect_kind("scanned.pdf", b"%PDF-1.7\n") == "pdf"
    assert detect_kind("data.csv", b"name,phone\nexample,123\n") == "csv"
    assert detect_kind("image.png", b"\x89PNG\r\n\x1a\n") == "image"


@pytest.mark.parametrize(("fmt", "filename"), [("PNG", "x.png"), ("JPEG", "x.jpg"), ("TIFF", "x.tif"), ("WEBP", "x.webp")])
def test_supported_image_formats_follow_existing_content_policy(fmt, filename):
    data = io.BytesIO()
    Image.new("RGB", (8, 8), "white").save(data, format=fmt)
    assert detect_kind(filename, data.getvalue()) == "image"


def test_corrupt_image_fails_safely():
    with pytest.raises(documents.UnsupportedFormat):
        documents._image_pages(b"\x89PNG\r\n\x1a\ncorrupt")


def test_recognized_line_preserves_box_and_requires_review(monkeypatch):
    image = Image.new("RGB", (220, 100), "white")
    page = documents.PageModel(1, 220, 100, [documents.Word("Patient", (10, 20, 70, 40), (1, 1), 20, True)], ocr=True)
    page.text, page.spans = documents.build_text(page.words)
    monkeypatch.setattr(documents, "_image_pages", lambda _: [(page, image, [])])
    monkeypatch.setattr(documents, "find_codes", lambda *_: [])
    monkeypatch.setattr(documents, "find_faces", lambda *_: [])
    monkeypatch.setattr("medshield.config.settings", lambda: SimpleNamespace(trocr_model_dir="configured"))
    monkeypatch.setattr(trocr, "ensure_available", lambda _: None)
    monkeypatch.setattr(trocr, "recognize_line", lambda *_: "Patient Name: Sita Rao")

    analysis = documents.analyze_document(b"synthetic", "image", DetectionEngine())
    assert "Patient Name: Sita Rao" in analysis.parsed.segments[0].text
    names = [f for f in analysis.findings if "Sita" in f.text]
    assert names and names[0].bbox
    assert names[0].bbox[0].x0 == 7 and names[0].bbox[0].x1 == 74
    assert any("ocr:coverage-review" in f.sources and f.route == Route.REVIEW and f.review == ReviewStatus.PENDING
               for f in analysis.findings)
    assert analysis.extra["meta"]["handwriting_ocr"]["confidence"] == "unavailable"
    line = analysis.extra["meta"]["handwriting_ocr"]["lines"][0]
    assert line["bbox"] == [7, 17, 74, 44] and line["segment"] == "p1"
    assert analysis.parsed.segments[0].text[line["start"]:line["end"]] == "Patient Name: Sita Rao"
    assert "text" not in line


def test_pdf_never_calls_trocr(monkeypatch):
    image = Image.new("RGB", (100, 100), "white")
    page = documents.PageModel(1, 100, 100, [], ocr=True)
    monkeypatch.setattr(documents, "_pdf_pages", lambda _: [(page, image, [])])
    monkeypatch.setattr(documents, "find_codes", lambda *_: [])
    monkeypatch.setattr(documents, "find_faces", lambda *_: [])
    monkeypatch.setattr("medshield.config.settings", lambda: SimpleNamespace(trocr_model_dir="configured"))
    monkeypatch.setattr(trocr, "ensure_available", lambda _: pytest.fail("PDF must not load TrOCR"))
    analysis = documents.analyze_document(b"synthetic", "pdf", DetectionEngine())
    assert "handwriting_ocr" not in analysis.extra["meta"]


def test_missing_model_is_explicit(tmp_path):
    with pytest.raises(trocr.TrOCRUnavailable, match="unavailable"):
        trocr.ensure_available(str(tmp_path))


def test_image_without_detected_lines_still_requires_review(monkeypatch):
    image = Image.new("RGB", (120, 60), "white")
    page = documents.PageModel(1, 120, 60, [], ocr=True)
    monkeypatch.setattr(documents, "_image_pages", lambda _: [(page, image, [])])
    monkeypatch.setattr(documents, "find_codes", lambda *_: [])
    monkeypatch.setattr(documents, "find_faces", lambda *_: [])
    monkeypatch.setattr("medshield.config.settings", lambda: SimpleNamespace(trocr_model_dir="configured"))
    monkeypatch.setattr(trocr, "ensure_available", lambda _: None)
    monkeypatch.setattr(trocr, "recognize_line", lambda *_: pytest.fail("No text region was detected"))
    result = documents.analyze_document(b"synthetic", "image", DetectionEngine())
    assert any("ocr:coverage-review" in finding.sources and finding.review == ReviewStatus.PENDING
               for finding in result.findings)


def test_high_confidence_form_value_is_a_candidate(monkeypatch):
    image = Image.new("RGB", (220, 100), "white")
    page = documents.PageModel(1, 220, 100, [
        documents.Word("Name:", (5, 20, 45, 40), (1, 1), 96, True),
        documents.Word("Priya", (80, 20, 120, 40), (2, 1), 96, True),
        documents.Word("Verma", (125, 20, 175, 40), (2, 1), 96, True),
    ], ocr=True)
    monkeypatch.setattr(trocr, "ensure_available", lambda _: None)
    monkeypatch.setattr(trocr, "recognize_line", lambda *_: "Priya Verma")
    lines = documents._augment_image_handwriting(page, image, "configured", [])
    assert len(lines) == 1 and lines[0]["bbox"] == [77, 17, 179, 44]
    assert page.text[lines[0]["start"]:lines[0]["end"]] == "Priya Verma"


def test_qr_region_is_not_sent_to_trocr(monkeypatch):
    image = Image.new("RGB", (120, 60), "white")
    page = documents.PageModel(1, 120, 60, [documents.Word("unreadable", (10, 10, 50, 30), (1, 1), 10, True)], ocr=True)
    monkeypatch.setattr(trocr, "ensure_available", lambda _: None)
    monkeypatch.setattr(trocr, "recognize_line", lambda *_: pytest.fail("QR region must not reach TrOCR"))
    assert documents._augment_image_handwriting(page, image, "configured", [documents.Code(None, (5, 5, 60, 40))]) == []


def test_visual_line_detects_name_when_tesseract_returns_no_words(monkeypatch):
    image = Image.new("RGB", (800, 180), "white")
    font = ImageFont.truetype(str(Path(__file__).resolve().parents[2] / "samples/fonts/Kalam-Regular.ttf"), 50)
    ImageDraw.Draw(image).text((40, 40), "Name - Asha Iyer", font=font, fill="black")
    page = documents.PageModel(1, 800, 180, [], ocr=True)
    monkeypatch.setattr(documents, "_image_pages", lambda _: [(page, image, [])])
    monkeypatch.setattr(documents, "find_codes", lambda *_: [])
    monkeypatch.setattr(documents, "find_faces", lambda *_: [])
    monkeypatch.setattr("medshield.config.settings", lambda: SimpleNamespace(trocr_model_dir="configured"))
    monkeypatch.setattr(trocr, "ensure_available", lambda _: None)
    monkeypatch.setattr(trocr, "recognize_line", lambda *_: "Name - Asha Iyer")
    analysis = documents.analyze_document(b"synthetic", "image", DetectionEngine())
    findings = [f for f in analysis.findings if f.entity_type.value == "PATIENT_NAME" and "Asha" in f.text]
    assert findings and findings[0].bbox and findings[0].bbox[0].x0 < 120
    assert any("ocr:coverage-review" in finding.sources and finding.review == ReviewStatus.PENDING for finding in analysis.findings)


def test_visual_line_detector_does_not_send_detected_faces(monkeypatch):
    image = Image.new("RGB", (800, 180), "white")
    font = ImageFont.truetype(str(Path(__file__).resolve().parents[2] / "samples/fonts/Kalam-Regular.ttf"), 50)
    ImageDraw.Draw(image).text((40, 40), "Name - Asha Iyer", font=font, fill="black")
    page = documents.PageModel(1, 800, 180, [], ocr=True)
    monkeypatch.setattr(trocr, "ensure_available", lambda _: None)
    monkeypatch.setattr(trocr, "recognize_line", lambda *_: pytest.fail("Face region must not reach TrOCR"))
    assert documents._augment_image_handwriting(page, image, "configured", [], [(0, 0, 800, 180)]) == []


def test_visual_fallback_avoids_rereading_a_well_covered_line(monkeypatch):
    from medshield.formats import line_detection

    image = Image.new("RGB", (200, 80), "white")
    page = documents.PageModel(1, 200, 80, [documents.Word("Clear", (10, 10, 90, 35), (1, 1), 95, True)], ocr=True)
    monkeypatch.setattr(line_detection, "visual_text_lines", lambda _: [(10, 10, 90, 35)])
    monkeypatch.setattr(trocr, "ensure_available", lambda _: None)
    monkeypatch.setattr(trocr, "recognize_line", lambda *_: pytest.fail("High-confidence covered line was reread"))
    assert documents._augment_image_handwriting(page, image, "configured", []) == []


def test_model_failure_does_not_fall_back_to_clean_image(monkeypatch):
    image = Image.new("RGB", (120, 60), "white")
    page = documents.PageModel(1, 120, 60, [], ocr=True)
    monkeypatch.setattr(documents, "_image_pages", lambda _: [(page, image, [])])
    monkeypatch.setattr("medshield.config.settings", lambda: SimpleNamespace(trocr_model_dir="missing"))
    with pytest.raises(trocr.TrOCRUnavailable):
        documents.analyze_document(b"synthetic", "image", DetectionEngine())


def test_upload_rejects_unavailable_configured_model_before_storing(monkeypatch, tmp_path, isolated_api_database):
    from medshield.api.app import create_app
    from medshield.api.routers import documents as document_routes

    monkeypatch.setattr(document_routes, "settings", lambda: SimpleNamespace(max_upload_mb=20, trocr_model_dir=str(tmp_path)))
    with TestClient(create_app()) as client:
        signup = client.post("/api/auth/signup", json={"organisation": "Synthetic OCR Clinic", "name": "Test Person",
                                                        "email": "trocr-test@example.test", "password": "Synthetic-pass-123"})
        assert signup.status_code == 201
        data = io.BytesIO()
        Image.new("RGB", (30, 30), "white").save(data, format="PNG")
        response = client.post("/api/documents", headers={"x-csrf-token": signup.json()["csrf"]},
                               files={"file": ("synthetic.png", data.getvalue(), "image/png")})
        assert response.status_code == 503
        assert "unavailable" in response.json()["detail"].lower()
        assert client.get("/api/documents").json() == []


def test_nonimage_upload_does_not_check_or_load_trocr(monkeypatch, tmp_path, isolated_api_database):
    from medshield.api.app import create_app
    from medshield.api.routers import documents as document_routes

    monkeypatch.setattr(document_routes, "settings", lambda: SimpleNamespace(max_upload_mb=20, trocr_model_dir=str(tmp_path)))
    monkeypatch.setattr(trocr, "check_local_availability", lambda _: pytest.fail("Non-image must not check TrOCR"))
    with TestClient(create_app()) as client:
        signup = client.post("/api/auth/signup", json={"organisation": "Synthetic PDF Clinic", "name": "Test Person",
                                                        "email": "trocr-nonimage@example.test", "password": "Synthetic-pass-123"})
        assert signup.status_code == 201
        headers = {"x-csrf-token": signup.json()["csrf"]}
        response = client.post("/api/documents", headers=headers, files={"file": ("synthetic.csv", b"value\n123\n", "text/csv")})
        assert response.status_code == 202
