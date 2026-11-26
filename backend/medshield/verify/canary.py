"""Keyed-hash canaries: exact leak detection without storing plaintext.

Before transformation we store ``HMAC(key, normalised value)`` for every value
the policy removes, plus every name token and phonetic key. After
transformation the *saved output* is re-extracted and every token and digit
run is hashed the same way. A match is a leak, by construction.

Plain SHA-256 is deliberately not used: a 10-digit phone number has only 10^10
possibilities and an unkeyed hash of it is brute-forced in seconds.
"""

from __future__ import annotations

import hashlib
import hmac
import re
from dataclasses import dataclass, field

from ..core.models import NAME_TYPES, EntityType as E, Finding
from ..core.normalize import compact, digit_view, digits_only
from ..core.scripts import phonetic_key, to_latin

_NUMERIC_TYPES = {
    E.AADHAAR, E.AADHAAR_VID, E.ABHA_NUMBER, E.PHONE, E.BANK_ACCOUNT, E.PIN_CODE, E.CLINICIAN_ID,
}
_DIGIT_RUN = re.compile(r"\d(?:[ \t\-.]?\n?[ \t]?\d)+")
_WORD = re.compile(r"[A-Za-zऀ-ൿ][A-Za-zऀ-ൿ'’]+")


@dataclass
class CanarySet:
    key: bytes
    values: dict[str, str] = field(default_factory=dict)  # hash -> entity type
    digits: dict[str, str] = field(default_factory=dict)
    digit_lengths: set[int] = field(default_factory=set)
    name_tokens: dict[str, str] = field(default_factory=dict)

    def _h(self, kind: str, v: str) -> str:
        return hmac.new(self.key, f"{kind}:{v}".encode(), hashlib.sha256).hexdigest()[:32]

    def add(self, f: Finding) -> None:
        et = f.entity_type.value
        c = compact(f.text)
        if len(c) >= 4:
            self.values[self._h("v", c)] = et
        d = digits_only(digit_view(f.text))
        if f.entity_type in _NUMERIC_TYPES or (len(d) >= 8 and len(d) >= len(c) * 0.6):
            if len(d) >= 6:
                self.digits[self._h("d", d)] = et
                self.digit_lengths.add(len(d))
        if f.entity_type in NAME_TYPES:
            for tok in _WORD.findall(f.text):
                latin = to_latin(tok)
                if len(latin) >= 3:
                    self.name_tokens[self._h("n", latin)] = et
                    k = phonetic_key(latin)
                    if len(k) >= 3:
                        self.name_tokens[self._h("p", k)] = et

    def to_dict(self) -> dict:
        return {"values": self.values, "digits": self.digits, "digit_lengths": sorted(self.digit_lengths),
                "name_tokens": self.name_tokens}

    @classmethod
    def from_dict(cls, key: bytes, d: dict) -> "CanarySet":
        return cls(key, d.get("values", {}), d.get("digits", {}), set(d.get("digit_lengths", [])), d.get("name_tokens", {}))

    def __len__(self) -> int:
        return len(self.values) + len(self.digits) + len(self.name_tokens)


@dataclass
class CanaryHit:
    entity_type: str
    start: int
    end: int
    kind: str


def scan(text: str, canaries: CanarySet, ignore: set[str] | None = None) -> list[CanaryHit]:
    ignore = ignore or set()
    hits: list[CanaryHit] = []
    dv = digit_view(text)
    runs = [m for m in _DIGIT_RUN.finditer(dv) if m.group(0) not in ignore]
    # Also test 2-3 *neighbouring* runs joined together: a number split by layout
    # ("2345 6789" / caption / "0124") is still the same 12 digits. Matching is exact
    # on keyed hashes, so joining adds coverage without adding false positives.
    for k in range(len(runs)):
        for width in (1, 2, 3):
            group = runs[k : k + width]
            if len(group) < width or (width > 1 and group[-1].start() - group[0].end() > 80):
                continue
            d = "".join(digits_only(g.group(0)) for g in group)
            hit = None
            for L in canaries.digit_lengths:
                for i in range(0, len(d) - L + 1):
                    h = canaries._h("d", d[i : i + L])
                    if h in canaries.digits:
                        hit = canaries.digits[h]
                        break
                if hit:
                    break
            if hit:
                for g in group:
                    hits.append(CanaryHit(hit, g.start(), g.end(), "digits" if width == 1 else "digits-split"))
    for m in _WORD.finditer(text):
        tok = m.group(0)
        if tok in ignore:
            continue
        latin = to_latin(tok)
        if len(latin) < 3:
            continue
        h = canaries._h("n", latin)
        hp = canaries._h("p", phonetic_key(latin)) if len(phonetic_key(latin)) >= 3 else None
        if h in canaries.name_tokens:
            hits.append(CanaryHit(canaries.name_tokens[h], m.start(), m.end(), "name-token"))
        elif hp and hp in canaries.name_tokens:
            hits.append(CanaryHit(canaries.name_tokens[hp], m.start(), m.end(), "name-phonetic"))
    # whole-value check on lines (catches e-mails, PAN, ABHA addresses...)
    for m in re.finditer(r"[^\s,;()\[\]]{4,}", text):
        if m.group(0) in ignore:
            continue
        h = canaries._h("v", compact(m.group(0)))
        if h in canaries.values:
            hits.append(CanaryHit(canaries.values[h], m.start(), m.end(), "value"))
    # de-duplicate overlapping hits
    hits.sort(key=lambda h: (h.start, -h.end))
    out: list[CanaryHit] = []
    for h in hits:
        if out and h.start < out[-1].end:
            continue
        out.append(h)
    return out
