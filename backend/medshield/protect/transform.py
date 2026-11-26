"""Apply a policy to the findings of one text segment."""

from __future__ import annotations

import re
from dataclasses import dataclass

from ..core.models import NAME_TYPES, EntityType as E, Finding, ReviewStatus, Route
from ..core.normalize import digit_view, digits_only
from ..detection.gazetteer import gazetteer
from .policy import Action, Policy
from .surrogates import Surrogator, year_of


@dataclass
class Replacement:
    finding_id: str
    entity_type: str
    action: str
    out_start: int
    out_end: int
    replacement: str


def acts_on(f: Finding) -> bool:
    """Which findings are transformed.

    High-confidence findings always; review findings unless a reviewer rejected
    them (privacy-first: pending items are protected and also block release);
    low-confidence suggestions never.
    """
    if f.review is ReviewStatus.REJECTED:
        return False
    if f.route is Route.SUGGEST:
        return f.review is ReviewStatus.CONFIRMED
    return True


def mask(etype: E, value: str) -> str:
    if etype in NAME_TYPES:
        return re.sub(r"[A-Za-z\u0900-\u0D7F]+", lambda m: m.group(0)[0] + "*" * (len(m.group(0)) - 1), value)
    if etype is E.EMAIL:
        local, _, domain = value.partition("@")
        return f"{local[:1]}***@{domain}"
    value = digit_view(value)
    d = digits_only(value)
    if len(d) >= 6:
        keep = 4
        seen = 0
        out = []
        total = len(d)
        for ch in value:
            if ch.isdigit():
                seen += 1
                out.append(ch if seen > total - keep else "X")
            else:
                out.append(ch)
        return "".join(out)
    if len(value) > 4:
        return "X" * (len(value) - 4) + value[-4:]
    return "X" * len(value)


def age_band(value: str) -> str:
    m = re.search(r"\d{1,3}", value)
    if not m:
        return "[AGE]"
    a = int(m.group(0))
    if a >= 90:
        return "90+"
    lo = a - a % 5
    return f"{lo}-{lo + 4}"


def generalize(etype: E, value: str) -> str:
    if etype is E.AGE:
        return age_band(value)
    if etype is E.PIN_CODE:
        d = digits_only(value)
        return d[:3] + "XXX" if len(d) == 6 else "[PIN]"
    if etype is E.ADDRESS:
        place = gazetteer().find_place(value)
        return f"[ADDRESS, {place.title()}]" if place else "[ADDRESS]"
    return f"[{etype.value}]"


def render(f: Finding, policy: Policy, sur: Surrogator, patient_key: str) -> tuple[str, Action]:
    action = policy.action(f.entity_type)
    v, et = f.text, f.entity_type
    if action is Action.KEEP:
        return v, action
    if action is Action.REDACT:
        return f"[{et.value}]", action
    if action is Action.MASK:
        return mask(et, v), action
    if action is Action.GENERALIZE:
        return generalize(et, v), action
    if action is Action.YEAR:
        y = year_of(v)
        return (y or f"[{et.value}]"), action
    if action is Action.SHIFT:
        shifted = sur.shift_date(v, patient_key)
        return (shifted or f"[{et.value}]"), action
    if action is Action.TOKEN:
        return sur.token(et, v), action
    if action is Action.SURROGATE:
        if et in NAME_TYPES:
            return sur.name(v, f.canonical), action
        return sur.identifier(et, v), action
    return f"[{et.value}]", action


def apply(text: str, findings: list[Finding], policy: Policy, sur: Surrogator, patient_key: str) -> tuple[str, list[Replacement]]:
    out: list[str] = []
    reps: list[Replacement] = []
    pos = 0
    olen = 0
    for f in sorted(findings, key=lambda x: x.start):
        if not acts_on(f) or f.start < pos:
            continue
        new, action = render(f, policy, sur, patient_key)
        if action is Action.KEEP:
            continue
        chunk = text[pos : f.start]
        out.append(chunk)
        olen += len(chunk)
        out.append(new)
        reps.append(Replacement(f.id, f.entity_type.value, action.value, olen, olen + len(new), new))
        olen += len(new)
        pos = f.end
    out.append(text[pos:])
    return "".join(out), reps


def patient_key(findings: list[Finding], fallback: str) -> str:
    """Stable per-patient key for date shifting: MRN, else canonical patient name."""
    for f in findings:
        if f.entity_type is E.MEDICAL_RECORD_NUMBER:
            return "mrn:" + re.sub(r"\W", "", f.text.lower())
    for f in findings:
        if f.entity_type is E.PATIENT_NAME and f.canonical:
            return "name:" + " ".join(sorted(f.canonical))
    return "doc:" + fallback
