"""Exercise the real worker on the repository's fictional image fixture only."""
from __future__ import annotations

import argparse
import os
import tempfile
import time
from pathlib import Path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("model_dir")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="medshield-trocr-check-") as temp:
        os.environ.update({"MEDSHIELD_TROCR_MODEL_DIR": str(Path(args.model_dir).resolve()),
                           "MEDSHIELD_DATA_DIR": temp, "MEDSHIELD_DATABASE_PROFILE": "local_offline",
                           "MEDSHIELD_DATABASE_URL": "sqlite:///" + (Path(temp) / "test.db").as_posix(),
                           "MEDSHIELD_SEED_DEMO": "0", "MEDSHIELD_SANDBOX": "1", "FIREBASE_PROJECT_ID": ""})
        from medshield import sandbox
        from medshield.core.models import ReviewStatus, Route
        from medshield.services import analysis_from_json, analysis_to_json, job_analyze, job_protect

        fixture = Path(__file__).resolve().parents[1] / "samples" / "handwritten_form.png"
        data = fixture.read_bytes()
        try:
            start = time.perf_counter()
            raw = sandbox.run(job_analyze, data, "image")
            analyzed = time.perf_counter()
            analysis = analysis_from_json(raw)
            info = analysis.extra["meta"]["handwriting_ocr"]
            coverage = [f for f in analysis.findings if "ocr:coverage-review" in f.sources]
            assert coverage and all(f.review == ReviewStatus.PENDING for f in coverage)
            text = analysis.parsed.segments[0].text
            recognized = "\n".join(text[line["start"]:line["end"]] for line in info["lines"])
            name_found = "priya" in recognized.lower() and "verma" in recognized.lower()
            phone_found = "9811122334" in "".join(c for c in recognized if c.isdigit())
            print(f"Image analysis: {analyzed - start:.2f} s; TrOCR lines: {info['recognized_lines']}; "
                  f"findings: {len(analysis.findings)}; mandatory review: yes; "
                  f"synthetic target name in TrOCR output: {name_found}; synthetic target phone: {phone_found}", flush=True)
            try:
                import psutil
                processes = list(getattr(sandbox._pool, "_processes", {}).values())
                if processes:
                    print(f"Worker RSS after analysis: {psutil.Process(processes[0].pid).memory_info().rss / 1024**2:.0f} MiB", flush=True)
            except (ImportError, OSError):
                print("Worker memory sample unavailable", flush=True)
            # Simulate a reviewer confirming all review findings on fictional data.
            for finding in analysis.findings:
                if finding.route == Route.REVIEW and finding.review == ReviewStatus.PENDING:
                    finding.review = ReviewStatus.CONFIRMED
            _, versions = sandbox.run(job_protect, data, analysis_to_json(analysis), "public", b"synthetic-test-secret" * 2, "")
            print(f"Protection + verification: {time.perf_counter() - analyzed:.2f} s; "
                  f"versions: {len(versions)}; final outcome: {versions[-1][2]['outcome']}", flush=True)
        finally:
            sandbox._reset_pool()


if __name__ == "__main__":
    main()
