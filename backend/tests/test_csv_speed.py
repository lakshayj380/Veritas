"""Regression checks for equivalent CSV detection and verification optimizations."""
import re

from medshield.core.normalize import compact
from medshield.detection.gazetteer import Gazetteer
from medshield.formats.structured import profile_columns
from medshield.verify.verifier import _is_replacement


def test_precompiled_place_lookup_preserves_boundaries_and_longest_match():
    gazetteer = Gazetteer()
    for text in ("Delhi", "New Delhi, India", "xdelhix", "DELHI; Pune", "Chennai-Mumbai", "राम शर्मा", ""):
        expected = None
        for place in gazetteer.places:
            if re.search(rf"\b{re.escape(place)}\b", text.lower()) and (expected is None or len(place) > len(expected)):
                expected = place
        assert gazetteer.find_place(text) == expected


def test_column_profile_only_visits_the_requested_nonempty_sample():
    class CountingRows(list):
        def __iter__(self):
            for row in super().__iter__():
                self.visited += 1
                yield row

    rows = CountingRows([[""], ["Ravi"], ["Neha"], ["Ram"], *[["unused"] for _ in range(1000)]])
    rows.visited = 0
    profile = profile_columns(["name"], rows, sample=3)
    assert profile[0]["sampled"] == 3
    assert rows.visited == 4


def test_cached_replacement_normalization_preserves_matching():
    produced = {"Asha Rao", "AB-123456", "राधा", "98765"}
    normalized = {compact(value) for value in produced}
    for value in ("Asha Rao", "asha rao", "Asha-Rao", "[PATIENT_NAME]", "AB-123456", "Other", "***", ""):
        assert _is_replacement(value, produced, normalized) == _is_replacement(value, produced)
