"""Script detection, transliteration and Indic phonetic keys.

The goal is a single *match key* per name token, whatever script or spelling it
was written in, so that ``राम शर्मा``, ``Ram Sharma``, ``RAM SHARMAA`` and an OCR
mangled ``Shrama`` can be recognised as the same person without any ML model.
"""

from __future__ import annotations

import re
import unicodedata
from functools import lru_cache

try:  # optional but installed by default
    from indic_transliteration import sanscript
    from indic_transliteration.sanscript import transliterate as _translit
except Exception:  # pragma: no cover - fallback path
    sanscript = None
    _translit = None

#: Unicode block -> (script name, sanscript scheme)
SCRIPT_BLOCKS: list[tuple[int, int, str, str | None]] = [
    (0x0900, 0x097F, "Devanagari", "devanagari"),
    (0x0980, 0x09FF, "Bengali", "bengali"),
    (0x0A00, 0x0A7F, "Gurmukhi", "gurmukhi"),
    (0x0A80, 0x0AFF, "Gujarati", "gujarati"),
    (0x0B00, 0x0B7F, "Odia", "oriya"),
    (0x0B80, 0x0BFF, "Tamil", "tamil"),
    (0x0C00, 0x0C7F, "Telugu", "telugu"),
    (0x0C80, 0x0CFF, "Kannada", "kannada"),
    (0x0D00, 0x0D7F, "Malayalam", "malayalam"),
]

INDIC_CHARS = r"ऀ-ൿ"
#: A word token: Latin letters, Indic letters + combining marks, apostrophes.
WORD = re.compile(rf"[A-Za-z{INDIC_CHARS}][A-Za-z{INDIC_CHARS}'’]*")


def script_of(token: str) -> str:
    for ch in token:
        cp = ord(ch)
        for lo, hi, name, _ in SCRIPT_BLOCKS:
            if lo <= cp <= hi:
                return name
        if ch.isascii() and ch.isalpha():
            return "Latin"
    return "Other"


def scheme_of(script: str) -> str | None:
    for _, _, name, scheme in SCRIPT_BLOCKS:
        if name == script:
            return scheme
    return None


@lru_cache(maxsize=20000)
def to_latin(token: str) -> str:
    """Transliterate an Indic token to plain lowercase Latin letters."""
    script = script_of(token)
    if script in ("Latin", "Other"):
        return token.lower()
    scheme = scheme_of(script)
    if _translit is None or scheme is None:
        return token.lower()
    try:
        latin = _translit(token, getattr(sanscript, scheme.upper()), sanscript.ITRANS)
    except Exception:
        return token.lower()
    latin = unicodedata.normalize("NFKD", latin)
    return "".join(c for c in latin.lower() if c.isascii() and c.isalpha())


@lru_cache(maxsize=20000)
def from_latin(token: str, script: str = "Devanagari") -> str:
    """Render a Latin name in an Indic script (used for same-script surrogates)."""
    scheme = scheme_of(script)
    if _translit is None or scheme is None:
        return token
    try:
        return _translit(token, sanscript.ITRANS, getattr(sanscript, scheme.upper()))
    except Exception:
        return token


_PHONETIC_RULES: list[tuple[str, str]] = [
    ("ksh", "x"), ("kch", "x"), ("chh", "c"), ("ch", "c"), ("sh", "s"), ("ph", "f"), ("th", "t"), ("dh", "d"),
    ("bh", "b"), ("kh", "k"), ("gh", "g"), ("jh", "j"), ("ee", "i"), ("ii", "i"), ("oo", "u"), ("uu", "u"),
    ("aa", "a"), ("w", "v"), ("z", "j"), ("q", "k"), ("y", "i"), ("ck", "k"),
]


@lru_cache(maxsize=50000)
def phonetic_key(token: str) -> str:
    """Indic-aware phonetic key.

    Laxmi == Lakshmi, Srinivas == Shrinivas, Mohammed == Muhammad (after the
    vowel folding below), Sharmaa == Sharma.
    """
    t = to_latin(token)
    t = re.sub(r"[^a-z]", "", t)
    if not t:
        return ""
    if t.startswith("shr"):
        t = "sr" + t[3:]
    for a, b in _PHONETIC_RULES:
        t = t.replace(a, b)
    # collapse doubled letters
    t = re.sub(r"(.)\1+", r"\1", t)
    # fold unstressed vowel variants: mohammed/muhammad -> mhmd style skeleton for long tokens
    head, rest = t[0], t[1:]
    rest = rest.rstrip("ah")
    if len(rest) >= 4:
        rest = re.sub(r"[aeiou]", "", rest)
    else:
        rest = re.sub(r"[eiou]", "i", rest)
    return head + rest


def is_indic(token: str) -> bool:
    return script_of(token) not in ("Latin", "Other")
