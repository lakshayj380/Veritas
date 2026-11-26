"""Read-only Neon round-trip diagnostic. Prints durations only, never SQL or credentials."""
from __future__ import annotations

import statistics
import time
import math

from sqlalchemy import text

from medshield.config import settings
from medshield.storage.db import engine


def report(label, samples):
    samples = sorted(samples)
    print(f"{label}: n={len(samples)} p50={statistics.median(samples):.0f}ms "
          f"p95={samples[math.ceil(len(samples) * 0.95) - 1]:.0f}ms max={samples[-1]:.0f}ms")


def main():
    if settings().database_profile != "neon_dev":
        raise SystemExit("Diagnostic requires the explicitly configured Neon development profile")
    eng = engine()
    with eng.connect() as conn:
        conn.execute(text("SELECT 1"))
        conn.rollback()
        query_times = []
        for _ in range(20):
            started = time.perf_counter()
            conn.execute(text("SELECT 1"))
            query_times.append((time.perf_counter() - started) * 1000)
        conn.rollback()
    acquisition_times = []
    for _ in range(10):
        started = time.perf_counter()
        with eng.connect():
            acquisition_times.append((time.perf_counter() - started) * 1000)
    report("reused SELECT 1", query_times)
    report("pooled checkout with pre-ping", acquisition_times)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print("Diagnostic failed:", type(exc).__name__)
        raise SystemExit(1)
