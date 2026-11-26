"""The MedSecure detection engine.

Eleven deterministic layers, no generative model:

 1 normalise      Unicode NFKC, zero-width removal, Indic digits, offset map
 2 OCR repair     O->0, l->1, S->5 ... inside digit-dominated tokens
 3 script         per-token Unicode script detection
 4 transliterate  Indic tokens -> Latin match keys
 5 patterns       regex + checksum/structure validation (Verhoeff, PAN, ...)
 6 anchors        multilingual labels: "Patient Name:", "नाम", "S/o", ...
 7 gazetteer      Indian first names / surnames with phonetic lookup
 8 NER            optional spaCy PERSON layer (discriminative, small)
 9 context        clinical lexicon, clinician titles, honorifics
10 propagation    every variant of a confirmed name, across the record
11 fusion         one scored finding per entity, routed auto/review/suggest
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from ..core.models import NAME_TYPES, EntityType, Finding, ReviewStatus, Route, Segment
from ..core.normalize import NormText, digit_view, normalize
from ..core.scripts import is_indic
from . import names as N
from .fields import field_type, is_clinical_field
from .fusion import Fused, fuse
from .ner import detect_ner, ner_available
from .patterns import Candidate, run_patterns
from .propagation import Canonical, canonical_from_text, propagate


@dataclass
class EngineConfig:
    use_ner: bool = True
    use_propagation: bool = True
    use_gazetteer: bool = True
    use_anchors: bool = True
    auto_threshold: float = 0.85
    review_threshold: float = 0.5
    #: tenant-specific identifiers, e.g. [("MEDICAL_RECORD_NUMBER", r"\bAIIMS/\d{6}\b", 0.95)]
    custom_patterns: list[tuple[str, str, float]] = field(default_factory=list)

    @classmethod
    def alternate(cls) -> "EngineConfig":
        """Configuration used by the independent verifier: different layers, lower bar."""
        return cls(use_ner=False, use_propagation=False, auto_threshold=0.6, review_threshold=0.4)


@dataclass
class _SegState:
    seg: Segment
    norm: NormText
    toks: list[N.Tok]
    cands: list[Candidate]
    fused: list[Fused] = field(default_factory=list)


class DetectionEngine:
    def __init__(self, config: EngineConfig | None = None) -> None:
        self.config = config or EngineConfig()
        self._custom = [(EntityType(t), re.compile(p), s) for t, p, s in self.config.custom_patterns]

    # ------------------------------------------------------------------ public

    @property
    def layers(self) -> list[str]:
        layers = ["normalise", "ocr-repair", "script", "transliterate", "patterns"]
        if self.config.use_anchors:
            layers.append("anchors")
        if self.config.use_gazetteer:
            layers.append("gazetteer")
        if self.config.use_ner and ner_available():
            layers.append("ner:spacy")
        layers.append("context")
        if self.config.use_propagation:
            layers.append("propagation")
        layers.append("fusion")
        return layers

    def analyze_text(self, text: str) -> list[Finding]:
        return self.analyze_segments([Segment("body", text)])

    def analyze_segments(self, segments: list[Segment]) -> list[Finding]:
        states = [self._first_pass(s) for s in segments]
        if self.config.use_propagation:
            canons = self._canonicals(states)
            for st in states:
                extra = propagate(st.norm.text, st.toks, canons)
                if extra:
                    st.cands.extend(extra)
                    st.fused = fuse(st.cands)
                    self._attach_canonical(st, canons)
        findings: list[Finding] = []
        for st in states:
            findings.extend(self._to_findings(st))
        self._cross_checks(findings)
        return findings

    # --------------------------------------------------------------- internals

    def _first_pass(self, seg: Segment) -> _SegState:
        norm = normalize(seg.text)
        text = norm.text
        toks = N.tokenize(text)
        cands: list[Candidate] = []
        hint = seg.type_hint or field_type(seg.label)
        if hint is not None and text.strip() and (seg.type_hint is not None or not is_clinical_field(seg.label)):
            lead = len(text) - len(text.lstrip())
            cands.append(Candidate(hint, lead, len(text.rstrip()), 0.95, "structure:field",
                                   f"Field '{seg.label}' holds {hint.value.replace('_', ' ').lower()}"))
        cands += run_patterns(text, digit_view(text))
        for etype, rx, score in self._custom:
            for m in rx.finditer(text):
                cands.append(Candidate(etype, m.start(), m.end(), score, "pattern:tenant", "Tenant-defined identifier pattern"))
        if self.config.use_anchors:
            cands += N.detect_anchored(text, toks)
            cands += N.detect_honorific(text, toks)
            cands += N.detect_addresses(text)
            cands += N.detect_apposition(text)
        if self.config.use_gazetteer:
            cands += N.detect_gazetteer(text, toks)
        if self.config.use_ner and not _mostly_indic(toks):
            cands += detect_ner(text)
        cands = self._context_filter(text, cands)
        return _SegState(seg, norm, toks, cands, fuse(cands))

    def _context_filter(self, text: str, cands: list[Candidate]) -> list[Candidate]:
        """Re-type person names by context; drop "names" that sit inside addresses."""
        addresses = [c for c in cands if c.entity_type is EntityType.ADDRESS]
        out = []
        for c in cands:
            if c.entity_type is EntityType.PERSON and not c.source.startswith("honorific") and any(
                a.start <= c.start and c.end <= a.end for a in addresses
            ):
                continue  # "Indira Nagar", "Gandhi Road": part of the address, not a person
            if c.entity_type is EntityType.PERSON:
                before = text[max(0, c.start - 28) : c.start].lower()
                if re.search(r"(?:\bdr\.?|\bdoctor|consultant|ref(?:erred)?\.?\s*by|seen\s+by|signed\s+by|डॉ\.?)\s*$", before):
                    c = Candidate(EntityType.CLINICIAN_NAME, c.start, c.end, c.score, c.source, c.reason + "; clinician context")
                elif re.search(r"(?:s/o|d/o|w/o|c/o|b/o)\s*(?:late\s+)?(?:shri\s+|smt\.?\s+|mr\.?\s+)?$", before):
                    c = Candidate(EntityType.RELATIVE_NAME, c.start, c.end, c.score, c.source, c.reason + "; relative marker")
            out.append(c)
        return out

    def _canonicals(self, states: list[_SegState]) -> list[Canonical]:
        seen: dict[tuple[str, ...], Canonical] = {}
        for st in states:
            for f in st.fused:
                if f.entity_type in NAME_TYPES and f.score >= self.config.auto_threshold:
                    srcs = " ".join(f.sources)
                    trusted = any(k in srcs for k in ("anchor:", "structure:", "honorific")) or (
                        "gazetteer" in srcs and "ner:" in srcs
                    )
                    c = canonical_from_text(st.norm.text[f.start : f.end], f.entity_type)
                    if c and trusted and (len(c.tokens) >= 2 or "anchor" in srcs or "structure" in srcs):
                        prev = seen.get(c.tokens)
                        if prev is None or _rank(c.entity_type) > _rank(prev.entity_type):
                            seen[c.tokens] = c
        # combine split first/last name fields (CSV "First Name" + "Last Name", FHIR given + family)
        split = [c for c in seen.values() if c.entity_type is EntityType.PATIENT_NAME and len(c.tokens) == 1]
        if len(split) >= 2:
            toks = tuple(t for c in split for t in c.tokens)
            combo = canonical_from_text(" ".join(toks), EntityType.PATIENT_NAME)
            if combo:
                seen[combo.tokens] = combo
        return list(seen.values())

    def _attach_canonical(self, st: _SegState, canons: list[Canonical]) -> None:
        for f in st.fused:
            if f.entity_type in NAME_TYPES and not f.canonical:
                c = canonical_from_text(st.norm.text[f.start : f.end], f.entity_type)
                if c:
                    best = max(canons, key=lambda k: len(set(k.keys) & set(c.keys)), default=None)
                    if best and set(best.keys) & set(c.keys):
                        f.canonical = best.tokens
                    else:
                        f.canonical = c.tokens

    def _to_findings(self, st: _SegState) -> list[Finding]:
        out = []
        cfg = self.config
        for n, f in enumerate(st.fused):
            if f.score < 0.4:
                continue
            s, e = st.norm.to_source(f.start, f.end)
            if f.score >= cfg.auto_threshold:
                route, review = Route.AUTO, ReviewStatus.NOT_REQUIRED
            elif f.score >= cfg.review_threshold:
                route, review = Route.REVIEW, ReviewStatus.PENDING
            else:
                route, review = Route.SUGGEST, ReviewStatus.NOT_REQUIRED
            if "propagation:clinician-guard" in f.sources:
                route, review = Route.REVIEW, ReviewStatus.PENDING
                f.reasons.insert(0, "Clinician shares a name with the patient; a reviewer decides")
            canonical = f.canonical
            if canonical is None and f.entity_type in NAME_TYPES:
                c = canonical_from_text(st.norm.text[f.start : f.end], f.entity_type)
                canonical = c.tokens if c else None
            out.append(Finding(
                entity_type=f.entity_type, start=s, end=e, text=st.seg.text[s:e], score=f.score,
                sources=sorted(dict.fromkeys(f.sources), key=_evidence_rank),
                reasons=sorted(dict.fromkeys(f.reasons), key=_reason_rank), segment=st.seg.id,
                route=route, review=review, canonical=canonical, id=f"{st.seg.id}:{n}",
            ))
        return out

    def _cross_checks(self, findings: list[Finding]) -> None:
        """PAN 5th character = initial of the holder's surname (for individuals)."""
        surnames = {f.canonical[-1][0] for f in findings if f.entity_type is EntityType.PATIENT_NAME and f.canonical}
        surnames |= {f.canonical[0][0] for f in findings if f.entity_type is EntityType.PATIENT_NAME and f.canonical}
        for f in findings:
            if f.entity_type is EntityType.PAN and len(f.text) == 10 and f.text[4].lower() in surnames:
                f.reasons.append("5th character matches an initial of the patient's name")
                f.score = min(0.99, f.score + 0.02)


_EVIDENCE_ORDER = ("structure:", "anchor:", "pattern:", "form:", "qr:", "honorific", "context:", "gazetteer",
                   "ner:", "propagation", "vision:", "ocr:")


def _evidence_rank(source: str) -> int:
    return next((i for i, p in enumerate(_EVIDENCE_ORDER) if source.startswith(p)), len(_EVIDENCE_ORDER))


def _reason_rank(reason: str) -> int:
    r = reason.lower()
    for i, key in enumerate(("field '", "value of label", "checksum", "structure", "follows", "label", "gazetteer",
                             "spacy", "match a name", "initials", "single token")):
        if key in r:
            return i
    return 6


def _mostly_indic(toks: list[N.Tok]) -> bool:
    if not toks:
        return False
    return sum(is_indic(t.text) for t in toks) / len(toks) > 0.6


def _rank(t: EntityType) -> int:
    return {EntityType.PATIENT_NAME: 3, EntityType.RELATIVE_NAME: 2, EntityType.PERSON: 1}.get(t, 0)
