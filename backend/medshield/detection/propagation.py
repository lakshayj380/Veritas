"""Entity propagation.

Once a name is known with high confidence (for example from a ``Patient Name:``
label) every other mention of that person in the record is found, whatever
the order, script, spelling or abbreviation:

    Ram Kumar Sharma  ->  SHARMA, RAM K.  |  Sharma Ram  |  R.K. Sharma  |  R.K.S.
                          Mr Sharma       |  राम शर्मा ji |  Shrama (OCR)

Matching is order-insensitive by construction: each token is matched against
the canonical token *set*, and a mention is accepted on the number and kind of
tokens that matched (full tokens, initials, honorific context).
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from rapidfuzz.distance import OSA

from ..core.models import EntityType as E
from ..core.scripts import is_indic, phonetic_key, to_latin
from .names import CLINICIAN_TITLES, HONORIFICS, STOP_WORDS, SUFFIX_HONORIFICS, Tok, _gap
from .patterns import Candidate


@dataclass(frozen=True)
class Canonical:
    tokens: tuple[str, ...]  # latin lower-case full tokens
    keys: tuple[str, ...]  # phonetic keys
    entity_type: E

    @property
    def initials(self) -> str:
        return "".join(t[0] for t in self.tokens)


def canonical_from_text(value: str, entity_type: E) -> Canonical | None:
    toks = [t for t in re.findall(r"[A-Za-zऀ-ൿ]+", value)]
    full = [to_latin(t) for t in toks if len(to_latin(t)) >= 2 and t.lower() not in HONORIFICS]
    if not full:
        return None
    return Canonical(tuple(full), tuple(phonetic_key(t) for t in full), entity_type)


def _full_match(tok: Tok, canon: Canonical, used: set[int]) -> int | None:
    latin = to_latin(tok.bare)
    if len(latin) < 2 or latin in STOP_WORDS:
        return None
    key = phonetic_key(latin)
    for idx, (ct, ck) in enumerate(zip(canon.tokens, canon.keys)):
        if idx in used:
            continue
        if latin == ct or (len(key) >= 2 and key == ck):
            return idx
        if len(latin) >= 5 and len(ct) >= 5 and OSA.normalized_similarity(latin, ct) >= 0.8:
            return idx
    return None


def _initial_match(tok: Tok, canon: Canonical, used: set[int]) -> int | None:
    if not tok.is_initial():
        return None
    letter = tok.bare.lower()
    for idx, ct in enumerate(canon.tokens):
        if idx not in used and ct[0] == letter:
            return idx
    return None


_JOIN = re.compile(r"[ \t]*,?[ \t]*|[ \t]*\.[ \t]*|")


def propagate(text: str, toks: list[Tok], canons: list[Canonical]) -> list[Candidate]:
    out: list[Candidate] = []
    if not canons:
        return out
    n = len(toks)
    for canon in canons:
        i = 0
        while i < n:
            used: set[int] = set()
            full = initials = 0
            j = i
            while j < n:
                if j > i and not _JOIN.fullmatch(_gap(text, toks[j - 1], toks[j])):
                    break
                hit = _full_match(toks[j], canon, used)
                if hit is not None:
                    used.add(hit)
                    full += 1
                    j += 1
                    continue
                hit = _initial_match(toks[j], canon, used)
                if hit is not None:
                    used.add(hit)
                    initials += 1
                    j += 1
                    continue
                break
            if j == i:
                # compact initials token: "RKS"
                b = toks[i].bare
                if 3 <= len(b) <= 4 and b.isupper() and b.isalpha():
                    ini = canon.initials
                    rot = ini[-1] + ini[:-1] if len(ini) > 1 else ini
                    if b.lower() in (ini, rot) and len(ini) == len(b):
                        out.append(Candidate(canon.entity_type, toks[i].start, toks[i].end, 0.84, "propagation:initials",
                                             f"Initials of {len(ini)}-part name found earlier in record", canon.tokens))
                i += 1
                continue
            first, last = i, j - 1
            prev = toks[first - 1] if first > 0 else None
            nxt = toks[last + 1] if last + 1 < n else None
            prev_close = prev is not None and len(_gap(text, prev, toks[first])) <= 2 and "\n" not in _gap(text, prev, toks[first])
            honor_before = prev_close and prev.low in HONORIFICS
            doctor_before = prev_close and prev.low in CLINICIAN_TITLES
            suffix_after = nxt is not None and nxt.low in SUFFIX_HONORIFICS and len(_gap(text, toks[last], nxt)) <= 2

            score, why = 0.0, ""
            if full >= 2:
                score, why = 0.93, f"{full} tokens match a name found earlier (order-insensitive)"
            elif full == 1 and initials >= 1:
                score, why = 0.9, "Name token plus matching initials"
            elif full == 0 and initials >= 3:
                score, why = 0.86, "All initials of a known name"
            elif full == 0 and initials == 2 and len(canon.tokens) == 2:
                score, why = 0.62, "Two initials of a known two-part name"
            elif full == 1 and (honor_before or suffix_after):
                score, why = 0.9, "Name token with honorific context"
            elif full == 1:
                tok = toks[first]
                strong = tok.is_capitalised() or is_indic(tok.text)
                score, why = (0.72 if strong else 0.55), "Single token of a known name (reviewer confirms)"

            if score and doctor_before:
                out.append(Candidate(E.CLINICIAN_NAME, toks[first].start, toks[last].end, 0.6, "propagation:clinician-guard",
                                     "Clinician shares a name with the patient; reviewer decides"))
            elif score:
                out.append(Candidate(canon.entity_type, toks[first].start, toks[last].end, score, "propagation", why, canon.tokens))
            i = j
    return out
