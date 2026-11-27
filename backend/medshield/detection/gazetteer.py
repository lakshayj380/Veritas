"""Name, place and clinical-term gazetteers with phonetic lookup."""

from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path

from ..core.scripts import phonetic_key, to_latin

DATA = Path(__file__).parent / "data"


def _load(name: str, sep: str = r"[\s|]+") -> set[str]:
    words: set[str] = set()
    for line in (DATA / name).read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        for w in re.split(sep, line):
            if w:
                words.add(w.lower())
    return words


class Gazetteer:
    def __init__(self) -> None:
        self.first = _load("first_names.txt")
        self.surnames = _load("surnames.txt")
        self.places = _load("places.txt", sep=r"\|")
        self._place_patterns = [(place, re.compile(rf"\b{re.escape(place)}\b")) for place in self.places]
        self.clinical = _load("clinical_terms.txt", sep=r"[|\s]+")
        self.first_keys = {phonetic_key(w) for w in self.first}
        self.surname_keys = {phonetic_key(w) for w in self.surnames}
        self.first_pool = sorted(self.first)
        self.surname_pool = sorted(self.surnames - {"kumar", "lal", "ali", "kaur"})

    @lru_cache(maxsize=50000)
    def kind(self, token: str) -> str | None:
        """Return 'first', 'surname', 'both' or None for a single token."""
        latin = to_latin(token.strip(".'’"))
        if len(latin) < 2 or latin in self.clinical:
            return None
        key = phonetic_key(latin)
        f = latin in self.first or (len(key) >= 3 and key in self.first_keys)
        s = latin in self.surnames or (len(key) >= 3 and key in self.surname_keys)
        if f and s:
            return "both"
        if f:
            return "first"
        if s:
            return "surname"
        return None

    def is_clinical(self, token: str) -> bool:
        return to_latin(token.strip(".'’,")) in self.clinical

    def find_place(self, text: str) -> str | None:
        low = text.lower()
        best = None
        for p, pattern in self._place_patterns:
            if pattern.search(low):
                if best is None or len(p) > len(best):
                    best = p
        return best


@lru_cache(maxsize=1)
def gazetteer() -> Gazetteer:
    return Gazetteer()
