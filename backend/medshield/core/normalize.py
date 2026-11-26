"""Text normalisation with an exact offset map back to the source.

Detection runs on a cleaned *view* of the text, but every finding must point
at the original characters so that redaction lands in the right place. All
transformations here are either length-preserving or recorded in ``index``.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

_DROP = {"​", "‌", "‍", "⁠", "﻿", "­"}
_DASHES = {"‐", "‑", "‒", "–", "—", "―", "−", "﹣", "－"}
_QUOTES = {"‘": "'", "’": "'", "‚": "'", "‛": "'", "“": '"', "”": '"', "„": '"'}


@dataclass
class NormText:
    text: str
    #: index[i] is the offset in the source of normalised character i.
    index: list[int]
    source_len: int

    def to_source(self, start: int, end: int) -> tuple[int, int]:
        if not self.index:
            return start, end
        s = self.index[min(start, len(self.index) - 1)]
        e = self.index[min(end, len(self.index)) - 1] + 1 if end > 0 else 0
        return s, max(s, e)


def normalize(source: str) -> NormText:
    out: list[str] = []
    index: list[int] = []
    for i, ch in enumerate(source):
        if ch in _DROP:
            continue
        if ch in _DASHES:
            out.append("-")
            index.append(i)
            continue
        if ch in _QUOTES:
            out.append(_QUOTES[ch])
            index.append(i)
            continue
        if ch.isdigit() and not ch.isascii():
            # Devanagari, Bengali, Gujarati, Tamil... digits -> ASCII digits.
            try:
                out.append(str(unicodedata.decimal(ch)))
                index.append(i)
                continue
            except (TypeError, ValueError):
                pass
        if ch == " " or ch == " ":
            out.append(" ")
            index.append(i)
            continue
        folded = unicodedata.normalize("NFKC", ch)
        for f in folded:
            out.append(f)
            index.append(i)
    return NormText("".join(out), index, len(source))


# --------------------------------------------------------------------------
# OCR confusion repair (length preserving)
# --------------------------------------------------------------------------

_OCR_TO_DIGIT = str.maketrans({"O": "0", "o": "0", "l": "1", "I": "1", "|": "1", "i": "1", "S": "5", "s": "5", "B": "8", "Z": "2", "z": "2"})
_TOKEN = re.compile(r"[A-Za-z0-9|]+")


def digit_view(text: str) -> str:
    """Repair OCR letter/digit confusions inside digit-dominated tokens.

    ``98765 4321O`` becomes ``98765 43210`` while ``Sharma`` stays untouched,
    because only tokens where digits already dominate are rewritten.
    """

    def fix(m: re.Match[str]) -> str:
        tok = m.group(0)
        digits = sum(c.isdigit() for c in tok)
        if len(tok) >= 3 and digits >= 2 and digits / len(tok) >= 0.6:
            return tok.translate(_OCR_TO_DIGIT)
        return tok

    return _TOKEN.sub(fix, text)


def digits_only(value: str) -> str:
    return "".join(c for c in value if c.isdigit())


def compact(value: str) -> str:
    """Lowercase alphanumeric-only key, used for comparisons and canaries."""
    return "".join(c for c in unicodedata.normalize("NFKC", value).lower() if c.isalnum())
