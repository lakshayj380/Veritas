"""Detect -> protect -> verify -> remediate, for every supported format.

This module is storage-agnostic: it takes bytes and returns bytes plus
reports. The API layer adds encryption, versioning, review and audit.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field

from .core.models import Finding, ReviewStatus, Route, Segment
from .detection.engine import DetectionEngine
from .formats.base import Parsed, UnsupportedFormat
from .formats.structured import HANDLERS
from .protect.policy import Policy
from .protect.surrogates import Surrogator
from .protect.transform import Replacement, apply, patient_key
from .verify.canary import CanarySet
from .verify.verifier import Outcome, Report, verify_segments

MAX_REMEDIATION_ATTEMPTS = 2

EXTENSIONS = {
    ".txt": "text", ".text": "text", ".md": "text", ".csv": "csv", ".tsv": "csv", ".xlsx": "xlsx", ".json": "json",
    ".fhir": "json", ".hl7": "hl7", ".pdf": "pdf", ".png": "image", ".jpg": "image", ".jpeg": "image",
    ".tif": "image", ".tiff": "image", ".webp": "image",
}


def detect_kind(filename: str, data: bytes) -> str:
    """Pick a handler from content first (magic bytes), extension second."""
    head = data[:8]
    if head.startswith(b"%PDF-"):
        return "pdf"
    if head.startswith(b"\x89PNG") or head.startswith(b"\xff\xd8\xff") or head[:4] in (b"II*\x00", b"MM\x00*") or data[8:12] == b"WEBP":
        return "image"
    if head.startswith(b"PK\x03\x04"):
        if filename.lower().endswith(".xlsx"):
            return "xlsx"
        raise UnsupportedFormat("ZIP-based file is not an .xlsx workbook")
    if data.lstrip()[:3] == b"MSH":
        return "hl7"
    ext = os.path.splitext(filename.lower())[1]
    kind = EXTENSIONS.get(ext)
    if kind in ("pdf", "image", "xlsx"):
        raise UnsupportedFormat(f"file content does not match its {ext} extension")
    stripped = data.lstrip()[:1]
    if kind is None and stripped in (b"{", b"["):
        return "json"
    return kind or "text"


_engine: DetectionEngine | None = None


def default_engine() -> DetectionEngine:
    global _engine
    if _engine is None:
        _engine = DetectionEngine()
    return _engine


@dataclass
class Analysis:
    kind: str
    parsed: Parsed
    findings: list[Finding]
    extra: dict = field(default_factory=dict)

    def record_of(self) -> dict[str, int]:
        return {s.id: i for i, rec in enumerate(self.parsed.records) for s in rec}


def analyze(data: bytes, kind: str, engine: DetectionEngine | None = None) -> Analysis:
    engine = engine or default_engine()
    if kind in ("pdf", "image"):
        from .formats.documents import analyze_document

        return analyze_document(data, kind, engine)
    handler = HANDLERS[kind]
    parsed = handler.parse(data)
    findings: list[Finding] = []
    for rec in parsed.records:
        findings += engine.analyze_segments(rec)
    return Analysis(kind, parsed, findings, {"profile": parsed.profile, "meta": parsed.meta})


@dataclass
class Protection:
    output: bytes
    replacements: list[Replacement]
    canaries: CanarySet
    produced: set[str]
    kept: set[str] = field(default_factory=set)


def protect(data: bytes, analysis: Analysis, policy: Policy, secret: bytes, salt: str = "",
            patient_keys: list[str | None] | None = None) -> Protection:
    if patient_keys is not None and len(patient_keys) != len(analysis.parsed.records):
        raise ValueError("patient key count does not match records")
    sur = Surrogator(secret, salt if policy.fingerprint else "")
    canaries = CanarySet(secret)
    kept = {w.lower() for f in analysis.findings if not policy.removes(f.entity_type)
            for w in re.findall(r"[\w\u0900-\u0D7F]+", f.text)}
    from .core.normalize import compact
    from .detection.gazetteer import gazetteer
    from .protect.policy import Action

    for f in analysis.findings:
        if policy.action(f.entity_type) is Action.GENERALIZE and f.entity_type.value == "ADDRESS":
            place = gazetteer().find_place(f.text)
            if place and compact(place) == compact(f.text):
                continue  # a bare city/district is retained by generalisation, by design
        if policy.removes(f.entity_type) and f.review is not ReviewStatus.REJECTED and (
            f.route is not Route.SUGGEST or f.review is ReviewStatus.CONFIRMED
        ):
            canaries.add(f)
    if analysis.kind in ("pdf", "image"):
        from .formats.documents import protect_document

        out, reps = protect_document(data, analysis, policy, sur)
        return Protection(out, reps, canaries, sur.produced, kept)
    handler = HANDLERS[analysis.kind]
    by_seg: dict[str, list[Finding]] = {}
    for f in analysis.findings:
        by_seg.setdefault(f.segment, []).append(f)
    texts: dict[str, str] = {}
    reps: list[Replacement] = []
    for rec_i, rec in enumerate(analysis.parsed.records):
        rec_findings = [f for s in rec for f in by_seg.get(s.id, [])]
        pkey = (patient_keys[rec_i] if patient_keys else None) or patient_key(rec_findings, f"record-{rec_i}")
        for seg in rec:
            fs = by_seg.get(seg.id)
            if not fs:
                continue
            new, r = apply(seg.text, fs, policy, sur, pkey)
            if new != seg.text:
                texts[seg.id] = new
                for x in r:
                    x.finding_id = x.finding_id or seg.id
                reps += r
    return Protection(handler.rebuild(data, analysis.parsed, texts), reps, canaries, sur.produced, kept)


def output_segments(kind: str, output: bytes) -> list[Segment]:
    handler = HANDLERS[kind]
    return [Segment(s.id, s.text) for s in handler.parse(output).segments]


def verify(kind: str, output: bytes, canaries: CanarySet, policy: Policy, produced: set[str],
           kept: set[str] | None = None) -> Report:
    if kind in ("pdf", "image"):
        from .formats.documents import verify_document

        return verify_document(kind, output, canaries, policy, produced, kept)
    try:
        segs = output_segments(kind, output)
    except Exception as exc:  # the output must re-parse, otherwise we cannot vouch for it
        from .verify.verifier import CheckResult, Outcome as O

        return Report(O.INCOMPLETE, [CheckResult("reparse", True, "error", type(exc).__name__)], [])
    return verify_segments(segs, canaries, policy, produced, kept=kept)


def remediate(kind: str, output: bytes, report: Report) -> tuple[bytes, list[dict]]:
    """Automatic fix for confirmed leaks: hard-redact the leaking spans."""
    if kind in ("pdf", "image"):
        from .formats.documents import remediate_document

        return remediate_document(kind, output, report)
    handler = HANDLERS[kind]
    parsed = handler.parse(output)
    seg_text = {s.id: s.text for s in parsed.segments}
    by_seg: dict[str, list] = {}
    for i in report.issues:
        if i.severity == "leak" and i.start >= 0:
            by_seg.setdefault(i.segment, []).append(i)
    texts, actions = {}, []
    for sid, issues in by_seg.items():
        t = seg_text.get(sid)
        if t is None:
            continue
        for i in sorted(issues, key=lambda x: -x.start):
            t = t[: i.start] + f"[{i.entity_type}]" + t[i.end :]
            actions.append({"segment": sid, "entity_type": i.entity_type, "check": i.check, "action": "redact"})
        texts[sid] = t
    return handler.rebuild(output, parsed, texts), actions


@dataclass
class Version:
    number: int
    output: bytes
    report: Report
    actions: list[dict] = field(default_factory=list)


def protect_and_verify(data: bytes, analysis: Analysis, policy: Policy, secret: bytes, salt: str = "",
                       patient_keys: list[str | None] | None = None) -> tuple[Protection, list[Version]]:
    """V1 = protected candidate; V2+ = automatic remediation, bounded."""
    prot = protect(data, analysis, policy, secret, salt, patient_keys)
    out = prot.output
    report = verify(analysis.kind, out, prot.canaries, policy, prot.produced, prot.kept)
    versions = [Version(1, out, report)]
    attempts = 0
    # A missing required check can make the overall outcome INCOMPLETE even
    # when another check has identified a definite leak. Repair those leaks
    # without changing the fail-closed outcome of the missing check.
    while any(issue.severity == "leak" for issue in report.issues) and attempts < MAX_REMEDIATION_ATTEMPTS:
        attempts += 1
        out, actions = remediate(analysis.kind, out, report)
        report = verify(analysis.kind, out, prot.canaries, policy, prot.produced, prot.kept)
        versions.append(Version(len(versions) + 1, out, report, actions))
    return prot, versions


def text_preview(kind: str, output: bytes, limit: int = 200_000) -> str:
    if kind in ("pdf", "image"):
        return ""
    text = output.decode("utf-8", errors="replace")
    return text[:limit]


def strip_ocr_noise(s: str) -> str:
    return re.sub(r"[ \t]+", " ", s)
