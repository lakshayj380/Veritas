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


_DEVA_MAP: dict[str, str] = {
    'अ': 'a', 'आ': 'aa', 'इ': 'i', 'ई': 'ee', 'उ': 'u', 'ऊ': 'oo', 'ऋ': 'ri',
    'ए': 'e', 'ऐ': 'ai', 'ओ': 'o', 'औ': 'au', 'अं': 'am', 'अः': 'ah',
    'क': 'k', 'ख': 'kh', 'ग': 'g', 'घ': 'gh', 'ङ': 'ng',
    'च': 'ch', 'छ': 'chh', 'ज': 'j', 'झ': 'jh', 'ञ': 'ny',
    'ट': 't', 'ठ': 'th', 'ड': 'd', 'ढ': 'dh', 'ण': 'n',
    'त': 't', 'थ': 'th', 'द': 'd', 'ध': 'dh', 'न': 'n',
    'प': 'p', 'फ': 'ph', 'ब': 'b', 'भ': 'bh', 'म': 'm',
    'य': 'y', 'र': 'r', 'ल': 'l', 'व': 'v', 'श': 'sh', 'ष': 'sh', 'स': 's', 'ह': 'h',
    'क्ष': 'ksh', 'त्र': 'tr', 'ज्ञ': 'gy',
    'ा': 'a', 'ि': 'i', 'ी': 'ee', 'ु': 'u', 'ू': 'oo', 'ृ': 'ri',
    'े': 'e', 'ै': 'ai', 'ो': 'o', 'ौ': 'au', 'ं': 'n', 'ँ': 'n', 'ः': 'h', '्': '',
    '़': '', '।': '.', '॥': '.'
}
_CONSONANTS = set('कखगघङचछजझञटठडढणतथदधनपफबभमयरलवशषसह')
_VOWEL_MATRAS = set('ािीुूृेैोौ')


def _deva_fallback(text: str) -> str:
    res: list[str] = []
    i = 0
    n = len(text)
    while i < n:
        ch = text[i]
        if ch in _DEVA_MAP:
            m = _DEVA_MAP[ch]
            if ch in _CONSONANTS:
                nxt = text[i + 1] if i + 1 < n else None
                if nxt == '्':
                    res.append(m)
                    i += 2
                    continue
                elif nxt in _VOWEL_MATRAS:
                    res.append(m)
                    i += 1
                    continue
                else:
                    if i + 1 == n or text[i + 1] in ' \t\n,.-':
                        res.append(m)
                    else:
                        res.append(m + 'a')
                    i += 1
                    continue
            else:
                res.append(m)
        else:
            res.append(ch)
        i += 1
    return ''.join(res)


@lru_cache(maxsize=20000)
def to_latin(token: str) -> str:
    """Transliterate an Indic token to plain lowercase Latin letters."""
    script = script_of(token)
    if script in ("Latin", "Other"):
        return token.lower()
    scheme = scheme_of(script)
    if _translit is None or scheme is None:
        if script == "Devanagari":
            return "".join(c for c in _deva_fallback(token).lower() if c.isascii() and c.isalpha())
        return token.lower()
    try:
        latin = _translit(token, getattr(sanscript, scheme.upper()), sanscript.ITRANS)
    except Exception:
        if script == "Devanagari":
            return "".join(c for c in _deva_fallback(token).lower() if c.isascii() and c.isalpha())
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
