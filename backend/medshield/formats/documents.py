"""PDF and image documents: text layer, OCR, handwriting fields, QR codes, faces.

Handwriting strategy: protect it, don't trust reading it. Printed labels such
as "Name", "Mobile" or "पता" are read reliably by OCR even when the ink next
to them is not, so the region to the right of a sensitive label is protected
whether or not the handwriting is legible. Whatever *is* legible also flows
through the normal detection engine, and illegible ink elsewhere on the page
is routed to a human reviewer. It is never silently passed as clean.
"""

from __future__ import annotations

import io
import logging
import os
import re
import shutil
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

import numpy as np
import pymupdf
from PIL import Image, ImageDraw, ImageFont

from ..core.models import BBox, EntityType as E, Finding, ReviewStatus, Route, Segment
from ..detection.engine import DetectionEngine
from ..protect.policy import Action, Policy
from ..protect.surrogates import Surrogator
from ..protect.transform import Replacement, acts_on, patient_key, render
from ..verify.canary import CanarySet, scan
from ..verify.verifier import CheckResult, Issue, Report, decide, verify_segments
from .base import Parsed, UnsupportedFormat

log = logging.getLogger(__name__)

RENDER_DPI = 200
MAX_PAGES = 50
MAX_PIXELS = 40_000_000
OCR_MIN_CHARS = 25  # a page with less native text than this is treated as scanned

#: Printed form labels whose neighbouring field is always sensitive.
FORM_LABELS: dict[str, E] = {
    "name": E.PATIENT_NAME, "patient": E.PATIENT_NAME, "naam": E.PATIENT_NAME, "नाम": E.PATIENT_NAME,
    "father": E.RELATIVE_NAME, "husband": E.RELATIVE_NAME, "guardian": E.RELATIVE_NAME, "पिता": E.RELATIVE_NAME,
    "पति": E.RELATIVE_NAME, "s/o": E.RELATIVE_NAME, "w/o": E.RELATIVE_NAME, "d/o": E.RELATIVE_NAME,
    "address": E.ADDRESS, "addr": E.ADDRESS, "पता": E.ADDRESS,
    "mobile": E.PHONE, "mob": E.PHONE, "phone": E.PHONE, "contact": E.PHONE, "मोबाइल": E.PHONE, "फोन": E.PHONE,
    "aadhaar": E.AADHAAR, "aadhar": E.AADHAAR, "आधार": E.AADHAAR,
    "uhid": E.MEDICAL_RECORD_NUMBER, "mrn": E.MEDICAL_RECORD_NUMBER, "abha": E.ABHA_NUMBER,
    "dob": E.DATE_OF_BIRTH, "signature": E.HANDWRITTEN_FIELD, "sign": E.HANDWRITTEN_FIELD, "हस्ताक्षर": E.HANDWRITTEN_FIELD,
    "email": E.EMAIL,
}


@dataclass
class Word:
    text: str
    box: tuple[float, float, float, float]  # in PDF points (or image pixels)
    line: tuple[int, int]
    conf: float = 100.0
    ocr: bool = False


@dataclass
class PageModel:
    number: int
    width: float
    height: float
    words: list[Word]
    text: str = ""
    spans: list[tuple[int, int, int]] = field(default_factory=list)  # (start, end, word index)
    ocr: bool = False


def build_text(words: list[Word]) -> tuple[str, list[tuple[int, int, int]]]:
    parts: list[str] = []
    spans = []
    pos = 0
    prev_line = None
    for i, w in enumerate(words):
        if prev_line is not None:
            sep = " " if w.line == prev_line else "\n"
            parts.append(sep)
            pos += 1
        parts.append(w.text)
        spans.append((pos, pos + len(w.text), i))
        pos += len(w.text)
        prev_line = w.line
    return "".join(parts), spans


@lru_cache(maxsize=1)
def tesseract_langs() -> str | None:
    try:
        import pytesseract
        configured = os.environ.get("MEDSHIELD_TESSERACT_CMD")
        if configured:
            pytesseract.pytesseract.tesseract_cmd = configured
        elif not shutil.which("tesseract"):
            if os.name == "nt":
                standard = Path(os.environ.get("ProgramFiles", "C:/Program Files")) / "Tesseract-OCR" / "tesseract.exe"
                if standard.is_file():
                    pytesseract.pytesseract.tesseract_cmd = str(standard)
            else:
                for candidate in (
                    Path("/opt/homebrew/bin/tesseract"),
                    Path("/usr/local/bin/tesseract"),
                    Path("/usr/bin/tesseract"),
                ):
                    if candidate.is_file() and os.access(candidate, os.X_OK):
                        pytesseract.pytesseract.tesseract_cmd = str(candidate)
                        break
        langs = set(pytesseract.get_languages(config=""))
    except Exception:
        return None
    wanted = [l for l in ("eng", "hin") if l in langs]
    return "+".join(wanted) if wanted else None


def ocr_words(img: Image.Image, scale: float) -> list[Word]:
    """OCR an image; boxes are multiplied by ``scale`` (pixels -> points)."""
    import pytesseract

    langs = tesseract_langs()
    if langs is None:
        raise RuntimeError("Tesseract OCR is not installed")
    data = pytesseract.image_to_data(img.convert("L"), lang=langs, output_type=pytesseract.Output.DICT, config="--psm 3")
    out = []
    for i, text in enumerate(data["text"]):
        t = (text or "").strip()
        if not t:
            continue
        x, y, w, h = data["left"][i], data["top"][i], data["width"][i], data["height"][i]
        line = (data["block_num"][i] * 1000 + data["par_num"][i], data["line_num"][i])
        out.append(Word(t, (x * scale, y * scale, (x + w) * scale, (y + h) * scale), line, float(data["conf"][i]), True))
    return out


def render_page(page: pymupdf.Page, dpi: int = RENDER_DPI) -> Image.Image:
    pix = page.get_pixmap(dpi=dpi, alpha=False)
    return Image.frombytes("RGB", (pix.width, pix.height), pix.samples)


# -------------------------------------------------------------------- QR codes


@dataclass
class Code:
    payload: str | None
    box: tuple[float, float, float, float]


def find_codes(img: Image.Image, scale: float) -> list[Code]:
    import cv2

    arr = cv2.cvtColor(np.array(img), cv2.COLOR_RGB2BGR)
    det = cv2.QRCodeDetector()
    codes: list[Code] = []
    # Propagate scanner failures: a failed scan cannot establish that an image
    # contains no codes. Verification will mark the required check incomplete.
    ok, payloads, points, _ = det.detectAndDecodeMulti(arr)
    if not ok:
        detected, points = det.detectMulti(arr)
        payloads = [None] * len(points) if detected and points is not None else []
    if points is not None:
        for payload, pts in zip(payloads, points):
            xs, ys = pts[:, 0], pts[:, 1]
            pad = 6
            codes.append(Code(payload or None, (float(xs.min() - pad) * scale, float(ys.min() - pad) * scale,
                                                float(xs.max() + pad) * scale, float(ys.max() + pad) * scale)))
    return codes


def find_faces(img: Image.Image, scale: float, regions: list[tuple[float, float, float, float]] | None) -> list[tuple]:
    try:
        import cv2
    except ImportError:
        return []

    if not hasattr(cv2, "CascadeClassifier") or not hasattr(cv2, "data") or not hasattr(cv2.data, "haarcascades"):
        return []

    cascade_path = getattr(cv2.data, "haarcascades", "") + "haarcascade_frontalface_default.xml"
    import os
    if not os.path.exists(cascade_path):
        return []

    try:
        cascade = cv2.CascadeClassifier(cascade_path)
        if cascade.empty():
            return []
    except Exception:
        return []

    gray = cv2.cvtColor(np.array(img), cv2.COLOR_RGB2GRAY)
    found = []
    areas = regions or [(0, 0, img.width * scale, img.height * scale)]
    for x0, y0, x1, y1 in areas:
        px = [int(v / scale) for v in (x0, y0, x1, y1)]
        crop = gray[max(0, px[1]) : px[3], max(0, px[0]) : px[2]]
        if crop.size == 0 or min(crop.shape) < 60:
            continue
        for (x, y, w, h) in cascade.detectMultiScale(crop, scaleFactor=1.1, minNeighbors=6, minSize=(48, 48)):
            found.append((float(px[0] + x) * scale, float(px[1] + y) * scale, float(px[0] + x + w) * scale,
                          float(px[1] + y + h) * scale))
    return found


# ------------------------------------------------------------- page models


def _pdf_pages(data: bytes) -> list[tuple[PageModel, Image.Image | None, list]]:
    try:
        doc = pymupdf.open(stream=data, filetype="pdf")
    except Exception as exc:
        raise UnsupportedFormat(f"unreadable PDF: {type(exc).__name__}") from exc
    if doc.needs_pass:
        raise UnsupportedFormat("encrypted PDF")
    if doc.page_count > MAX_PAGES:
        raise UnsupportedFormat(f"PDF has {doc.page_count} pages (limit {MAX_PAGES})")
    out = []
    for pno, page in enumerate(doc):
        # content-stream order keeps logical reading order for digital PDFs (a caption
        # printed later at the same height must not split an Aadhaar number in two)
        words = [Word(w[4], tuple(w[:4]), (w[5], w[6])) for w in page.get_text("words", sort=False)]
        native = sum(len(w.text) for w in words)
        img = render_page(page)
        scale = 72 / RENDER_DPI
        ocr = False
        if native < OCR_MIN_CHARS:
            try:
                words = ocr_words(img, scale)
                ocr = True
            except RuntimeError:
                words = []
        images = [tuple(i["bbox"]) for i in page.get_image_info()]
        pm = PageModel(pno + 1, page.rect.width, page.rect.height, words, ocr=ocr)
        pm.text, pm.spans = build_text(words)
        out.append((pm, img, images))
    doc.close()
    return out


def _image_pages(data: bytes) -> list[tuple[PageModel, Image.Image, list]]:
    try:
        img = Image.open(io.BytesIO(data))
        if img.width * img.height > MAX_PIXELS:
            raise UnsupportedFormat("image exceeds pixel limit")
        img = img.convert("RGB")
    except UnsupportedFormat:
        raise
    except Exception as exc:
        raise UnsupportedFormat(f"unreadable image: {type(exc).__name__}") from exc
    words = ocr_words(img, 1.0)
    pm = PageModel(1, img.width, img.height, words, ocr=True)
    pm.text, pm.spans = build_text(words)
    return [(pm, img, [])]


def _augment_image_handwriting(pm: PageModel, image: Image.Image, model_dir: str, codes: list[Code], faces: list[tuple] | None = None) -> list[dict]:
    """Add detected handwriting-line alternatives without replacing Tesseract output.

    Tesseract boxes establish evidence of text and preserve image coordinates;
    they do not constitute a reliable handwriting classifier or coverage proof.
    """
    from .trocr import MAX_LINES, ensure_available, recognize_line

    ensure_available(model_dir)
    lines: dict[tuple[int, int], list[Word]] = {}
    for word in pm.words:
        lines.setdefault(word.line, []).append(word)
    candidates: list[tuple[tuple[int, int, int, int], str]] = []
    # Existing printed labels identify sensitive form fields. Use detected words
    # within those regions as text evidence; never send the label itself.
    for finding in _form_fields(pm):
        if "form:label-region" not in finding.sources:
            continue
        field = finding.bbox[0]
        words = [w for w in pm.words if w.box[0] >= field.x0 and w.box[2] <= field.x1 + 2
                 and w.box[1] < field.y1 and w.box[3] > field.y0]
        if words:
            candidates.append(((int(min(w.box[0] for w in words)), int(min(w.box[1] for w in words)),
                                int(max(w.box[2] for w in words)), int(max(w.box[3] for w in words))), "form-field"))
    for words in lines.values():
        if any(0 <= w.conf < 70 for w in words):
            candidates.append(((int(min(w.box[0] for w in words)), int(min(w.box[1] for w in words)),
                                int(max(w.box[2] for w in words)), int(max(w.box[3] for w in words))), "low-confidence"))
    from .line_detection import visual_text_lines
    for box in visual_text_lines(image):
        x0, y0, x1, y1 = box
        matched = [w for w in pm.words if min(w.box[3], y1) - max(w.box[1], y0) >= .4 * min(w.box[3] - w.box[1], y1 - y0)
                   and w.box[0] < x1 and w.box[2] > x0]
        covered_width = sum(max(0, min(w.box[2], x1) - max(w.box[0], x0)) for w in matched)
        if matched and covered_width >= .7 * (x1 - x0) and all(w.conf >= 70 for w in matched):
            continue  # already read with high-confidence word coverage
        candidates.append((box, "visual-text"))
    candidates.sort(key=lambda item: (item[0][1], item[0][0]))
    added: list[tuple[int, tuple[int, int, int, int], int]] = []
    selected: list[tuple[int, int, int, int]] = []
    for box, _reason in candidates:
        x0, y0 = max(0, box[0] - 3), max(0, box[1] - 3)
        x1, y1 = min(image.width, box[2] + 4), min(image.height, box[3] + 4)
        if x1 <= x0 or y1 <= y0:
            continue
        def overlap(other):
            return max(0, min(x1, other[2]) - max(x0, other[0])) * max(0, min(y1, other[3]) - max(y0, other[1]))
        if any(overlap(code.box) > 0 for code in codes) or any(overlap(face) > 0 for face in (faces or [])):
            continue
        if any(overlap(existing) >= .6 * min((x1-x0)*(y1-y0), (existing[2]-existing[0])*(existing[3]-existing[1])) for existing in selected):
            continue
        if len(selected) >= MAX_LINES:
            break
        index = len(selected)
        selected.append((x0, y0, x1, y1))
        text = recognize_line(image.crop((x0, y0, x1, y1)), model_dir)
        if text:
            # Entire line box is intentionally retained: token-level locations
            # and calibrated confidence are not provided by this model.
            pm.words.append(Word(text, (x0, y0, x1, y1), (-1, index), conf=-1, ocr=True))
            added.append((len(pm.words) - 1, (x0, y0, x1, y1), index))
    pm.text, pm.spans = build_text(pm.words)
    spans = {wi: (start, end) for start, end, wi in pm.spans}
    return [{"segment": f"p{pm.number}", "page": pm.number, "reading_order": order,
             "bbox": list(box), "start": spans[wi][0], "end": spans[wi][1], "confidence": "unavailable"}
            for wi, box, order in added]


def _boxes_for(pm: PageModel, start: int, end: int) -> list[BBox]:
    by_line: dict[tuple, list[float]] = {}
    for s, e, wi in pm.spans:
        if s < end and start < e:
            w = pm.words[wi]
            b = by_line.setdefault(w.line, [w.box[0], w.box[1], w.box[2], w.box[3]])
            b[0], b[1], b[2], b[3] = min(b[0], w.box[0]), min(b[1], w.box[1]), max(b[2], w.box[2]), max(b[3], w.box[3])
    return [BBox(pm.number, *b) for b in by_line.values()]


def _form_fields(pm: PageModel) -> list[Finding]:
    """Handwriting-safe: protect the region next to each sensitive printed label."""
    out = []
    lines: dict[tuple, list[Word]] = {}
    for w in pm.words:
        lines.setdefault(w.line, []).append(w)
    for words in lines.values():
        words.sort(key=lambda w: w.box[0])
        for k, w in enumerate(words):
            key = re.sub(r"[^\w/ऀ-ॿ]", "", w.text.lower())
            etype = FORM_LABELS.get(key)
            if etype is None:
                continue
            # the field ends at the next label on the same line, or the page edge
            end_x = pm.width - 4
            for nxt in words[k + 1 :]:
                if re.sub(r"[^\w/ऀ-ॿ]", "", nxt.text.lower()) in FORM_LABELS and nxt.text.rstrip().endswith(":"):
                    end_x = nxt.box[0] - 4
                    break
            h = w.box[3] - w.box[1]
            x0 = w.box[2] + 2
            if end_x - x0 < 10:
                continue
            box = BBox(pm.number, x0, w.box[1] - h * 0.6, end_x, w.box[3] + h * 0.6)
            out.append(Finding(E.HANDWRITTEN_FIELD, -1, -1, "", 0.9, ["form:label-region"],
                               [f"Field next to printed label '{w.text.strip(':')}' ({etype.value.replace('_', ' ').lower()}); "
                                "protected whether or not the handwriting is legible"],
                               segment=f"p{pm.number}", bbox=[box]))
    # illegible ink: low-confidence OCR words not inside a protected field
    covered = [b for f in out for b in f.bbox]
    weak = [w for w in pm.words if w.ocr and 0 <= w.conf < 45 and len(w.text) >= 2 and not any(
        b.x0 <= w.box[0] and w.box[2] <= b.x1 + 1 and b.y0 <= w.box[1] and w.box[3] <= b.y1 for b in covered)]
    by_line: dict[tuple, list[Word]] = {}
    for w in weak:
        by_line.setdefault(w.line, []).append(w)
    for ws in by_line.values():
        x0 = min(w.box[0] for w in ws); y0 = min(w.box[1] for w in ws)
        x1 = max(w.box[2] for w in ws); y1 = max(w.box[3] for w in ws)
        out.append(Finding(E.HANDWRITTEN_FIELD, -1, -1, "", 0.6, ["ocr:low-confidence"],
                           [f"{len(ws)} low-confidence OCR word(s): possible handwriting; reviewer decides"],
                           segment=f"p{pm.number}", route=Route.REVIEW, review=ReviewStatus.PENDING,
                           bbox=[BBox(pm.number, x0, y0, x1, y1)]))
    return out


def analyze_document(data: bytes, kind: str, engine: DetectionEngine):
    from ..pipeline import Analysis
    from ..config import settings

    pages = _pdf_pages(data) if kind == "pdf" else _image_pages(data)
    trocr_enabled = kind == "image" and bool(settings().trocr_model_dir)
    trocr_lines: list[dict] = []
    image_codes = {}
    image_faces = {}
    if trocr_enabled:
        for pm, img, _ in pages:
            image_codes[pm.number] = find_codes(img, 1.0)
            image_faces[pm.number] = find_faces(img, 1.0, None)
            trocr_lines.extend(_augment_image_handwriting(pm, img, settings().trocr_model_dir, image_codes[pm.number], image_faces[pm.number]))
    segs = [Segment(f"p{pm.number}", pm.text) for pm, _, _ in pages]
    findings = engine.analyze_segments(segs)
    by_page = {f"p{pm.number}": pm for pm, _, _ in pages}
    for f in findings:
        f.bbox = _boxes_for(by_page[f.segment], f.start, f.end)
    extra_findings: list[Finding] = []
    codes_meta = []
    for pm, img, images in pages:
        scale = (72 / RENDER_DPI) if kind == "pdf" else 1.0
        if pm.ocr:
            extra_findings += _form_fields(pm)
        if trocr_enabled:
            # Neither Tesseract line detection nor TrOCR provides complete image
            # coverage. Require a human decision rather than calling it clean.
            extra_findings.append(Finding(E.HANDWRITTEN_FIELD, -1, -1, "", 0.0, ["ocr:coverage-review"],
                                          ["Handwriting coverage is unverified and not scored; review the image before release"],
                                          segment=f"p{pm.number}", route=Route.REVIEW, review=ReviewStatus.PENDING,
                                          bbox=[BBox(pm.number, 0, 0, pm.width, pm.height)]))
        if img is not None:
            for code in image_codes[pm.number] if trocr_enabled else find_codes(img, scale):
                box = BBox(pm.number, *code.box)
                if code.payload:
                    inner = engine.analyze_text(code.payload)
                    kinds = sorted({x.entity_type.value for x in inner})
                    why = ("payload contains " + ", ".join(kinds)) if kinds else "payload treated as a patient record locator"
                    extra_findings.append(Finding(E.QR_CODE, -1, -1, "", 0.95, ["qr:decoded-locally"], [why],
                                                  segment=f"p{pm.number}", bbox=[box]))
                    codes_meta.append({"page": pm.number, "decoded": True, "entities": kinds})
                else:
                    extra_findings.append(Finding(E.QR_CODE, -1, -1, "", 0.7, ["qr:undecodable"],
                                                  ["Code detected but not decodable: a failed decode is never called clean"],
                                                  segment=f"p{pm.number}", route=Route.REVIEW, review=ReviewStatus.PENDING,
                                                  bbox=[box]))
                    codes_meta.append({"page": pm.number, "decoded": False})
            for fb in image_faces[pm.number] if trocr_enabled else find_faces(img, scale, images if kind == "pdf" else None):
                extra_findings.append(Finding(E.FACE, -1, -1, "", 0.85, ["vision:face"], ["Face in embedded image"],
                                              segment=f"p{pm.number}", bbox=[BBox(pm.number, *fb)]))
    for n, f in enumerate(extra_findings):
        f.id = f"{f.segment}:v{n}"
    parsed = Parsed([segs])
    meta = {"pages": len(pages), "ocr_pages": [pm.number for pm, _, _ in pages if pm.ocr],
            "page_sizes": [[pm.width, pm.height] for pm, _, _ in pages], "codes": codes_meta}
    if trocr_enabled:
        from .trocr import MODEL_ID, MODEL_REVISION
        meta["handwriting_ocr"] = {"model": MODEL_ID, "revision": MODEL_REVISION,
                                   "recognized_lines": len(trocr_lines), "lines": trocr_lines, "confidence": "unavailable",
                                   "coverage": "requires_review"}
    return Analysis(kind, parsed, findings + extra_findings, {"meta": meta})


# ----------------------------------------------------------------- protection

_LATIN_SAFE = re.compile(r"^[\x20-\x7e]*$")


def _fit_font(text: str, width: float, height: float) -> float:
    if not text:
        return 0
    return max(4.0, min(height * 0.8, width / max(1, len(text)) * 1.8))


def protect_document(data: bytes, analysis, policy: Policy, sur: Surrogator):
    reps: list[Replacement] = []
    pkey = patient_key(analysis.findings, "document")
    plan: list[tuple[BBox, str, bool]] = []  # (box, replacement text, black box?)
    for f in analysis.findings:
        if not acts_on(f) or not f.bbox:
            continue
        action = policy.action(f.entity_type)
        if action is Action.KEEP:
            continue
        if f.text:
            new, action = render(f, policy, sur, pkey)
        else:
            new = ""
        black = action is Action.REDACT or not new or not _LATIN_SAFE.match(new)
        reps.append(Replacement(f.id, f.entity_type.value, action.value, -1, -1, new if not black else f"[{f.entity_type.value}]"))
        for k, b in enumerate(f.bbox):
            plan.append((b, new if (k == 0 and not black) else "", black))
    if analysis.kind == "pdf":
        doc = pymupdf.open(stream=data, filetype="pdf")
        for b, text, black in plan:
            page = doc[b.page - 1]
            rect = pymupdf.Rect(b.x0 - 1, b.y0 - 1, b.x1 + 1, b.y1 + 1)
            if black:
                page.add_redact_annot(rect, fill=(0.05, 0.07, 0.12))
            else:
                page.add_redact_annot(rect, text=text, fontname="helv", fontsize=_fit_font(text, rect.width, rect.height),
                                      fill=(1, 1, 1), text_color=(0.05, 0.07, 0.12), align=pymupdf.TEXT_ALIGN_LEFT)
        for page in doc:
            page.apply_redactions(images=pymupdf.PDF_REDACT_IMAGE_PIXELS, graphics=pymupdf.PDF_REDACT_LINE_ART_REMOVE_IF_TOUCHED)
        _scrub(doc)
        out = doc.tobytes(garbage=4, deflate=True, clean=True, no_new_id=True)
        doc.close()
        return out, reps
    img = Image.open(io.BytesIO(data)).convert("RGB")
    draw = ImageDraw.Draw(img)
    for b, text, black in plan:
        draw.rectangle([b.x0 - 2, b.y0 - 2, b.x1 + 2, b.y1 + 2], fill=(13, 18, 31) if black else (255, 255, 255))
        if text and not black:
            try:
                font = ImageFont.truetype("DejaVuSans.ttf", int(max(10, (b.y1 - b.y0) * 0.8)))
            except OSError:
                font = ImageFont.load_default()
            draw.text((b.x0, b.y0), text, fill=(13, 18, 31), font=font)
    buf = io.BytesIO()
    Image.frombytes("RGB", img.size, img.tobytes()).save(buf, format="PNG")  # fresh image: no EXIF / text chunks
    return buf.getvalue(), reps


def _scrub(doc: pymupdf.Document) -> None:
    doc.scrub(attached_files=True, clean_pages=True, embedded_files=True, hidden_text=True, javascript=True,
              metadata=True, redactions=True, remove_links=True, reset_fields=True, reset_responses=True,
              thumbnails=True, xml_metadata=True)
    for page in doc:
        for annot in list(page.annots() or []):
            page.delete_annot(annot)
        for widget in list(page.widgets() or []):
            page.delete_widget(widget)
    doc.set_metadata({})


# ---------------------------------------------------------------- verification


def _issue_boxes(pm: PageModel, start: int, end: int) -> list[float]:
    bs = _boxes_for(pm, start, end)
    if not bs:
        return []
    return [min(b.x0 for b in bs), min(b.y0 for b in bs), max(b.x1 for b in bs), max(b.y1 for b in bs)]


def verify_document(kind: str, output: bytes, canaries: CanarySet, policy: Policy, produced: set[str], kept=None) -> Report:
    checks: list[CheckResult] = []
    issues: list[Issue] = []
    if kind == "pdf":
        doc = pymupdf.open(stream=output, filetype="pdf")
        native_pages = []
        for pno, page in enumerate(doc):
            words = [Word(w[4], tuple(w[:4]), (w[5], w[6])) for w in page.get_text("words", sort=False)]
            pm = PageModel(pno + 1, page.rect.width, page.rect.height, words)
            pm.text, pm.spans = build_text(words)
            native_pages.append(pm)
        rendered = [(native_pages[i], render_page(doc[i])) for i in range(doc.page_count)]
        scale = 72 / RENDER_DPI
        structural = _pdf_structure(doc, output)
        doc.close()
    else:
        img = Image.open(io.BytesIO(output))
        native_pages = []
        rendered = [(PageModel(1, img.width, img.height, []), img.convert("RGB"))]
        scale = 1.0
        structural = [_image_metadata(img)]

    # text layer: canary + alternate detector
    if native_pages:
        base = verify_segments([Segment(f"p{pm.number}", pm.text) for pm in native_pages], canaries, policy, produced, kept=kept)
        by_seg = {f"p{pm.number}": pm for pm in native_pages}
        for i in base.issues:
            pm = by_seg.get(i.segment)
            if pm is not None:
                i.page = pm.number
                i.detail += f" @box {[round(v, 1) for v in _issue_boxes(pm, i.start, i.end)]}"
        for c in base.checks:
            c.name = "text_layer_" + c.name
        checks += base.checks
        issues += base.issues

    # OCR of the *rendered* output: catches text burned into images
    ocr = CheckResult("ocr_rescan", True, "passed", "Rendered pages re-read with OCR and compared to canaries")
    ocr_alt = CheckResult("ocr_alternate_detector", True, "passed", "Alternate detector applied to rendered-page OCR")
    try:
        for pm, img in rendered:
            words = ocr_words(img, scale)
            opm = PageModel(pm.number, pm.width, pm.height, words)
            opm.text, opm.spans = build_text(words)
            for h in scan(opm.text, canaries, ignore=produced):
                box = _issue_boxes(opm, h.start, h.end)
                ocr.issues.append(Issue("ocr_rescan", "leak", h.entity_type, f"p{pm.number}", h.start, h.end, pm.number,
                                        f"Visible in rendered page @box {[round(v, 1) for v in box]}"))
            alt_report = verify_segments([Segment(f"p{pm.number}", opm.text)], canaries, policy, produced, kept=kept)
            alt_check = next(c for c in alt_report.checks if c.name == "alternate_detector")
            if alt_check.status in ("error", "skipped"):
                ocr_alt.status = "error"
                ocr_alt.detail = "Alternate detector could not inspect rendered-page OCR"
            for issue in alt_check.issues:
                issue.check = "ocr_alternate_detector"
                issue.page = pm.number
                issue.detail += f" @box {[round(v, 1) for v in _issue_boxes(opm, issue.start, issue.end)]}"
                ocr_alt.issues.append(issue)
        ocr.status = "failed" if ocr.issues else "passed"
        if ocr_alt.status != "error" and any(i.severity == "leak" for i in ocr_alt.issues):
            ocr_alt.status = "failed"
    except Exception as exc:
        ocr.status, ocr.detail = "error", f"OCR unavailable: {type(exc).__name__}"
        ocr_alt.status, ocr_alt.detail = "error", "Rendered-page OCR could not be inspected"
    checks.append(ocr)
    checks.append(ocr_alt)
    issues += ocr.issues
    issues += ocr_alt.issues

    # QR / barcodes re-detected on rendered output
    qr = CheckResult("qr_rescan", True, "passed", "Codes re-detected and decoded locally on rendered output")
    try:
        for pm, img in rendered:
            for code in find_codes(img, scale):
                qr.issues.append(Issue("qr_rescan", "leak", E.QR_CODE.value, f"p{pm.number}", page=pm.number,
                                       detail=f"Code still present @box {[round(v, 1) for v in code.box]}"))
        qr.status = "failed" if qr.issues else "passed"
    except Exception as exc:
        qr.status, qr.detail = "error", type(exc).__name__
    checks.append(qr)
    issues += qr.issues

    checks += structural
    for c in structural:
        issues += c.issues
    return Report(decide(checks, issues), checks, issues)


def _pdf_structure(doc: pymupdf.Document, raw: bytes) -> list[CheckResult]:
    res = []
    meta = {k: v for k, v in (doc.metadata or {}).items() if v and k not in ("format", "encryption")}
    xmp = doc.get_xml_metadata() or ""
    c = CheckResult("metadata", True, "passed", "Info dictionary and XMP empty")
    if meta or xmp.strip():
        c.status = "failed"
        c.issues.append(Issue("metadata", "leak", "METADATA", "document", detail=f"{len(meta)} info field(s), XMP={'yes' if xmp.strip() else 'no'}"))
    res.append(c)
    c = CheckResult("embedded_objects", True, "passed", "No attachments, annotations, form fields or JavaScript")
    js = any(re.search(r"/(JavaScript|JS)\b", doc.xref_object(x) or "") for x in range(1, doc.xref_length()))
    annots = sum(len(list(p.annots() or [])) for p in doc)
    widgets = sum(len(list(p.widgets() or [])) for p in doc)
    if doc.embfile_count() or js or annots or widgets:
        c.status = "failed"
        c.issues.append(Issue("embedded_objects", "leak", "EMBEDDED_OBJECT", "document",
                              detail=f"attachments={doc.embfile_count()} annotations={annots} fields={widgets} javascript={js}"))
    res.append(c)
    c = CheckResult("incremental_updates", True, "passed", "Single revision: no recoverable earlier versions")
    if raw.count(b"%%EOF") > 1:
        c.status = "failed"
        c.issues.append(Issue("incremental_updates", "leak", "REVISION_HISTORY", "document", detail=f"{raw.count(b'%%EOF')} revisions"))
    res.append(c)
    c = CheckResult("hidden_text", True, "passed", "No invisible, white or off-page text")
    for pno, page in enumerate(doc):
        for span in page.get_texttrace():
            if not any(not chr(char[0]).isspace() for char in span.get("chars", ())):
                continue
            r = pymupdf.Rect(span["bbox"])
            tiny = span.get("size", 10) < 1.5
            off = not r.intersects(page.rect)
            invisible = span.get("type") == 3 or span.get("opacity", 1) <= 0
            color = span.get("color") or ()
            white = bool(color) and all(v >= 0.99 for v in color) and not _on_dark(page, r, span.get("seqno", -1))
            if tiny or off or invisible or white:
                c.status = "failed"
                reason = "invisible text" if invisible else "tiny" if tiny else "off-page" if off else "white text"
                box = [round(v, 1) for v in r]
                c.issues.append(Issue("hidden_text", "review", "HIDDEN_TEXT", f"p{pno + 1}", page=pno + 1,
                                      detail=f"{reason} @box {box}"))
    res.append(c)
    return res


def _on_dark(page: pymupdf.Page, r: pymupdf.Rect, text_seq: int) -> bool:
    """Recognize a dark background only when it precedes text and remains visible."""
    for d in page.get_drawings():
        fill = d.get("fill")
        if not fill or not isinstance(fill, (list, tuple)):
            continue
        dark = sum(fill) < (1.35 if len(fill) == 3 else 0.45)
        rect = pymupdf.Rect(d["rect"])
        if dark and d.get("seqno", -1) < text_seq and (rect.contains(r) or (rect.intersects(r) and abs(rect & r) >= 0.7 * abs(r))):
            for seq, (kind, bbox, *_) in enumerate(page.get_bboxlog()):
                if seq > text_seq and kind.startswith("fill-") and pymupdf.Rect(bbox).intersects(r):
                    return False
            return True
    return False


def _image_metadata(img: Image.Image) -> CheckResult:
    c = CheckResult("image_metadata", True, "passed", "No EXIF / text chunks")
    exif = img.getexif()
    if len(exif) or any(k for k in img.info if k not in ("dpi", "gamma", "srgb")):
        c.status = "failed"
        c.issues.append(Issue("image_metadata", "leak", "METADATA", "image", detail=f"exif={len(exif)} info={sorted(img.info)}"))
    return c


# ---------------------------------------------------------------- remediation

_BOX = re.compile(r"@box \[([-\d., ]+)\]")


def remediate_document(kind: str, output: bytes, report: Report):
    actions = []
    boxes: list[tuple[int, list[float]]] = []
    for i in report.issues:
        if i.severity != "leak":
            continue
        m = _BOX.search(i.detail or "")
        if m and i.page:
            vals = [float(v) for v in m.group(1).split(",")]
            if len(vals) == 4:
                boxes.append((i.page, vals))
                actions.append({"page": i.page, "entity_type": i.entity_type, "check": i.check, "action": "redact-region"})
    if kind == "pdf":
        doc = pymupdf.open(stream=output, filetype="pdf")
        for pno, b in boxes:
            doc[pno - 1].add_redact_annot(pymupdf.Rect(b[0] - 2, b[1] - 2, b[2] + 2, b[3] + 2), fill=(0.05, 0.07, 0.12))
        for page in doc:
            page.apply_redactions(images=pymupdf.PDF_REDACT_IMAGE_PIXELS)
        _scrub(doc)
        actions.append({"action": "scrub-and-rewrite"})
        out = doc.tobytes(garbage=4, deflate=True, clean=True, no_new_id=True)
        doc.close()
        return out, actions
    img = Image.open(io.BytesIO(output)).convert("RGB")
    draw = ImageDraw.Draw(img)
    for _, b in boxes:
        draw.rectangle([b[0] - 3, b[1] - 3, b[2] + 3, b[3] + 3], fill=(13, 18, 31))
    buf = io.BytesIO()
    Image.frombytes("RGB", img.size, img.tobytes()).save(buf, format="PNG")
    actions.append({"action": "re-encode"})
    return buf.getvalue(), actions


def page_png(data: bytes, kind: str, page: int, dpi: int = 110) -> bytes:
    """Render one page for the review UI."""
    if kind == "pdf":
        doc = pymupdf.open(stream=data, filetype="pdf")
        pix = doc[page - 1].get_pixmap(dpi=dpi, alpha=False)
        out = pix.tobytes("png")
        doc.close()
        return out
    img = Image.open(io.BytesIO(data)).convert("RGB")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()
