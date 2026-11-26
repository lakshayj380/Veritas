"""Independent, fail-closed verification of protected output.

The verifier never trusts the transformer's own success flag. It re-reads the
saved output and runs complementary methods with known shared blind spots:

1. canary      keyed-hash exact match against every removed value
2. alternate   a *differently configured* detector (no NER, no propagation,
               lower thresholds) over the output; it shares recognizers with
               the primary detector and is not an independent implementation
3. structure   format-specific checks (PDF metadata, attachments, hidden text,
               OCR of rendered pages, QR re-decode...), supplied by handlers

Any check that errors or cannot run makes the result VERIFICATION_INCOMPLETE,
never a pass. Reports carry entity types and locations only, never values.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from enum import Enum
from typing import Callable

from ..core.models import EntityType as E, Segment
from ..core.normalize import compact
from ..detection.engine import DetectionEngine, EngineConfig
from ..protect.policy import Policy
from .canary import CanarySet, scan


class Outcome(str, Enum):
    PASSED = "PASSED_REQUIRED_CHECKS"
    LEAK = "LEAK_DETECTED"
    HITL = "HITL_REQUIRED"
    INCOMPLETE = "VERIFICATION_INCOMPLETE"


@dataclass
class Issue:
    check: str
    severity: str  # "leak" | "review"
    entity_type: str
    segment: str
    start: int = -1
    end: int = -1
    page: int | None = None
    detail: str = ""

    def to_dict(self) -> dict:
        return {k: v for k, v in self.__dict__.items() if v not in (None, -1, "")} | {"severity": self.severity}


@dataclass
class CheckResult:
    name: str
    required: bool
    status: str  # "passed" | "failed" | "error" | "skipped"
    detail: str = ""
    issues: list[Issue] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {"name": self.name, "required": self.required, "status": self.status, "detail": self.detail,
                "issues": len(self.issues)}


@dataclass
class Report:
    outcome: Outcome
    checks: list[CheckResult]
    issues: list[Issue]

    @property
    def coverage(self) -> float:
        req = [c for c in self.checks if c.required]
        done = [c for c in req if c.status in ("passed", "failed")]
        return round(len(done) / len(req), 3) if req else 0.0

    def to_dict(self) -> dict:
        return {
            "outcome": self.outcome.value,
            "coverage": self.coverage,
            "checks": [c.to_dict() for c in self.checks],
            "issues": [i.to_dict() for i in self.issues],
        }


StructureCheck = Callable[[], CheckResult]

_alt_engine: DetectionEngine | None = None


def _alternate() -> DetectionEngine:
    global _alt_engine
    if _alt_engine is None:
        _alt_engine = DetectionEngine(EngineConfig.alternate())
    return _alt_engine


_TAG = re.compile(r"\[[A-Z_]+(?:, [^\]]+)?\]")


def _is_replacement(text: str, produced: set[str], normalized_produced: set[str] | None = None) -> bool:
    if _TAG.fullmatch(text.strip()):
        return True
    words = re.findall(r"[\wऀ-ൿ]+", text)
    if not words:
        return True
    if compact(text) in (normalized_produced if normalized_produced is not None else {compact(p) for p in produced}):
        return True
    return all(w in produced or re.fullmatch(r"[A-Z]{2,5}-[0-9A-F]{6}|X+|\*+|[A-Z]?\**", w) for w in words)


def verify_segments(
    segments: list[Segment],
    canaries: CanarySet,
    policy: Policy,
    produced: set[str],
    structure_checks: list[StructureCheck] | None = None,
    kept: set[str] | None = None,
) -> Report:
    checks: list[CheckResult] = []
    issues: list[Issue] = []

    # 1. canary ---------------------------------------------------------------
    try:
        found: list[Issue] = []
        for seg in segments:
            for h in scan(seg.text, canaries, ignore=produced):
                found.append(Issue("canary", "leak", h.entity_type, seg.id, h.start, h.end,
                                   detail=f"Exact {h.kind} match with a removed value"))
        checks.append(CheckResult("canary", True, "failed" if found else "passed",
                                  f"{len(canaries)} keyed hashes compared", found))
        issues += found
    except Exception as exc:  # fail closed
        checks.append(CheckResult("canary", True, "error", f"{type(exc).__name__}"))

    # 2. alternate detector ---------------------------------------------------
    try:
        found = []
        alt = _alternate()
        normalized_produced = {compact(p) for p in produced}
        tags = {s.id: [m.span() for m in _TAG.finditer(s.text)] for s in segments}
        for f in alt.analyze_segments([Segment(s.id, s.text, None, None) for s in segments]):
            if any(a < f.end and f.start < b for a, b in tags.get(f.segment, [])):
                continue  # inside a replacement tag such as [CLINICIAN_NAME]
            if not policy.removes(f.entity_type) or f.entity_type in (E.DATE, E.AGE, E.BED_WARD):
                continue  # kept by policy, or quasi-identifiers already transformed
            if _is_replacement(f.text, produced, normalized_produced):
                continue
            if kept and all(w.lower() in kept for w in re.findall(r"[\w\u0900-\u0D7F]+", f.text)):
                continue  # value the policy deliberately keeps (e.g. clinician name under Research)
            if f.score >= 0.85:
                found.append(Issue("alternate", "leak", f.entity_type.value, f.segment, f.start, f.end,
                                   detail="Alternate detector: " + (f.reasons[0] if f.reasons else "match")))
            elif f.score >= 0.55:
                found.append(Issue("alternate", "review", f.entity_type.value, f.segment, f.start, f.end,
                                   detail="Possible residual identifier; reviewer decides"))
        status = "failed" if any(i.severity == "leak" for i in found) else "passed"
        checks.append(CheckResult("alternate_detector", True, status, "Regex + gazetteer, no NER, lower thresholds", found))
        issues += found
    except Exception as exc:
        checks.append(CheckResult("alternate_detector", True, "error", f"{type(exc).__name__}"))

    # 3. structure ------------------------------------------------------------
    for fn in structure_checks or []:
        try:
            res = fn()
        except Exception as exc:
            res = CheckResult(getattr(fn, "__name__", "structure"), True, "error", f"{type(exc).__name__}: {exc}"[:160])
        checks.append(res)
        issues += res.issues

    return Report(decide(checks, issues), checks, issues)


VALID_STATUSES = {"passed", "failed", "error", "skipped"}


def decide(checks: list[CheckResult], issues: list[Issue], mandatory_checks: set[str] | None = None) -> Outcome:
    all_issues = [*issues, *(issue for check in checks for issue in check.issues)]
    if any(issue.severity == "leak" for issue in all_issues):
        return Outcome.LEAK
    names = [check.name for check in checks]
    required = [check for check in checks if check.required]
    if (not required or len(names) != len(set(names))
            or any(check.status not in VALID_STATUSES for check in checks)
            or (mandatory_checks is not None and not mandatory_checks.issubset(names))
            or any(check.status in ("error", "skipped") for check in required)
            or any(check.status == "failed" and not any(issue.severity in ("review", "leak") for issue in check.issues)
                   for check in required)):
        return Outcome.INCOMPLETE
    if any(issue.severity == "review" for issue in all_issues):
        return Outcome.HITL
    return Outcome.PASSED
