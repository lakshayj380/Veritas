"""Merge overlapping candidates from every layer into one finding per entity."""

from __future__ import annotations

from dataclasses import dataclass, field

from ..core.models import EntityType as E
from .patterns import Candidate

PRIORITY: dict[E, int] = {
    E.AADHAAR: 95, E.AADHAAR_VID: 95, E.ABHA_NUMBER: 95, E.ABHA_ADDRESS: 95, E.PAN: 93, E.EMAIL: 92, E.UPI_ID: 92,
    E.PHONE: 90, E.PASSPORT: 90, E.DRIVING_LICENCE: 90, E.VOTER_ID: 88, E.AADHAAR_MASKED: 88, E.BANK_ACCOUNT: 88,
    E.IFSC: 86, E.MEDICAL_RECORD_NUMBER: 87, E.INSURANCE_ID: 86, E.CLINICIAN_ID: 89, E.VEHICLE_REG: 83,
    E.PATIENT_NAME: 82, E.RELATIVE_NAME: 81, E.CLINICIAN_NAME: 79, E.PERSON: 78, E.ADDRESS: 76, E.URL: 75,
    E.IP_ADDRESS: 74, E.PIN_CODE: 60, E.DATE_OF_BIRTH: 58, E.DATE: 55, E.AGE: 50, E.BED_WARD: 40,
}


@dataclass
class Fused:
    entity_type: E
    start: int
    end: int
    score: float
    sources: list[str] = field(default_factory=list)
    reasons: list[str] = field(default_factory=list)
    canonical: tuple[str, ...] | None = None


def _noisy_or(a: float, b: float) -> float:
    return min(0.99, 1 - (1 - a) * (1 - b))


def fuse(cands: list[Candidate]) -> list[Fused]:
    """Greedy, privacy-first fusion.

    Candidates are taken by (priority, score). A candidate overlapping an
    accepted finding of the same type is merged (noisy-OR score, union span).
    A different-type candidate that is fully contained is absorbed as
    supporting evidence; a partial overlap extends the accepted span so no
    characters of either candidate are left unprotected.
    """
    # merge same-type duplicates first
    order = sorted(cands, key=lambda c: (-PRIORITY.get(c.entity_type, 50), -c.score, c.start))
    accepted: list[Fused] = []
    for c in order:
        if c.end <= c.start:
            continue
        hit = None
        for f in accepted:
            if c.start < f.end and f.start < c.end:
                hit = f
                break
        if hit is None:
            accepted.append(Fused(c.entity_type, c.start, c.end, c.score, [c.source], [c.reason], c.canonical))
            continue
        if c.canonical and not hit.canonical:
            hit.canonical = c.canonical
        if hit.entity_type == c.entity_type:
            hit.score = _noisy_or(hit.score, c.score)
            hit.start, hit.end = min(hit.start, c.start), max(hit.end, c.end)
            if c.source not in hit.sources:
                hit.sources.append(c.source)
                hit.reasons.append(c.reason)
        elif hit.start <= c.start and c.end <= hit.end:
            if c.source not in hit.sources:
                hit.sources.append(c.source)
        elif c.start <= hit.start and hit.end <= c.end and c.score >= 0.8:
            # bigger span of another type swallows the accepted one (e.g. address containing PIN)
            hit.entity_type = c.entity_type if PRIORITY.get(c.entity_type, 50) >= PRIORITY.get(hit.entity_type, 50) - 20 else hit.entity_type
            hit.start, hit.end = c.start, c.end
            hit.sources.append(c.source)
            hit.reasons.append(c.reason)
            hit.score = max(hit.score, c.score)
        else:
            hit.start, hit.end = min(hit.start, c.start), max(hit.end, c.end)
            hit.sources.append(c.source)
            hit.reasons.append(c.reason + " (overlapping span merged)")
    # second pass: accepted spans may now overlap each other after extension
    accepted.sort(key=lambda f: f.start)
    merged: list[Fused] = []
    for f in accepted:
        if merged and f.start < merged[-1].end:
            m = merged[-1]
            if PRIORITY.get(f.entity_type, 50) > PRIORITY.get(m.entity_type, 50):
                m.entity_type = f.entity_type
            m.end = max(m.end, f.end)
            m.score = max(m.score, f.score)
            m.sources += [s for s in f.sources if s not in m.sources]
            m.reasons += f.reasons
        else:
            merged.append(f)
    return merged
