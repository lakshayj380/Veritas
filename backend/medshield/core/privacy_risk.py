"""Aggregate privacy diagnostics for already transformed records.

These are descriptive metrics, not proof against re-identification. No
quasi-identifier values or diagnoses are returned to the caller.
"""
from __future__ import annotations

from collections import defaultdict
from typing import Iterable, Mapping


def summarize_quasi_identifiers(records: Iterable[Mapping[str, str]], *, threshold: int = 2) -> dict:
    if threshold < 2:
        raise ValueError("threshold must be at least two")
    groups: dict[tuple[str, str, str], list[str]] = defaultdict(list)
    eligible = 0
    for record in records:
        key = tuple(record.get(field, "").strip().casefold() for field in ("age", "location", "date"))
        if sum(bool(value) for value in key) < 2:
            continue
        eligible += 1
        groups[key].append(record.get("diagnosis", "").strip().casefold())
    if not groups:
        return {"eligible_records": 0, "groups": 0, "minimum_k": None, "unique_records": 0,
                "below_k_records": 0, "minimum_l": None, "k_threshold": threshold}
    sizes = [len(values) for values in groups.values()]
    # l-diversity is only meaningful for groups where every row has a diagnosis.
    diversity = [len(set(values)) for values in groups.values() if all(values)]
    return {"eligible_records": eligible, "groups": len(groups), "minimum_k": min(sizes),
            "unique_records": sum(size for size in sizes if size == 1),
            "below_k_records": sum(size for size in sizes if size < threshold),
            "minimum_l": min(diversity) if diversity else None, "k_threshold": threshold}
