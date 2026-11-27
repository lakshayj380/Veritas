"""Similarity and string distance utilities with pure-standard-library fallbacks.

Provides drop-in replacements for rapidfuzz when the C++ extension is unavailable,
guaranteeing identical or conservative matching behavior without external dependencies.
"""
from __future__ import annotations

import difflib

try:
    from rapidfuzz.fuzz import ratio as _rf_ratio
    from rapidfuzz.distance import OSA as _rf_osa
    _HAS_RAPIDFUZZ = True
except ImportError:
    _rf_ratio = None
    _rf_osa = None
    _HAS_RAPIDFUZZ = False


def ratio(s1: str, s2: str) -> float:
    """Return similarity ratio in [0.0, 100.0].

    Matches RapidFuzz Indel ratio semantics. Uses SequenceMatcher when RapidFuzz
    is unavailable.
    """
    if _HAS_RAPIDFUZZ and _rf_ratio is not None:
        return float(_rf_ratio(s1, s2))
    if s1 == s2:
        return 100.0
    if not s1 or not s2:
        return 0.0
    return round(difflib.SequenceMatcher(None, s1, s2).ratio() * 100.0, 1)


def osa_distance(s1: str, s2: str) -> int:
    """Optimal String Alignment (OSA) distance (Levenshtein with transpositions)."""
    len1, len2 = len(s1), len(s2)
    d: dict[tuple[int, int], int] = {}
    for i in range(-1, len1 + 1):
        d[(i, -1)] = i + 1
    for j in range(-1, len2 + 1):
        d[(-1, j)] = j + 1
    for i in range(len1):
        for j in range(len2):
            cost = 0 if s1[i] == s2[j] else 1
            d[(i, j)] = min(
                d[(i - 1, j)] + 1,        # deletion
                d[(i, j - 1)] + 1,        # insertion
                d[(i - 1, j - 1)] + cost  # substitution
            )
            if i > 0 and j > 0 and s1[i] == s2[j - 1] and s1[i - 1] == s2[j]:
                d[(i, j)] = min(d[(i, j)], d[(i - 2, j - 2)] + 1)  # transposition
    return d[(len1 - 1, len2 - 1)]


class _OSAFallback:
    @staticmethod
    def normalized_similarity(s1: str, s2: str) -> float:
        """Normalized similarity in [0.0, 1.0]."""
        if s1 == s2:
            return 1.0
        m = max(len(s1), len(s2))
        if m == 0:
            return 1.0
        dist = osa_distance(s1, s2)
        return max(0.0, 1.0 - dist / m)


if _HAS_RAPIDFUZZ and _rf_osa is not None:
    OSA = _rf_osa
else:
    OSA = _OSAFallback
