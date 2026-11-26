"""Central pytest fixtures and reporting hooks for MedSecure security tests."""

import os
import sys
import time
import json
import tempfile
from pathlib import Path

import pytest

ROOT_DIR = Path(__file__).resolve().parents[1]
BACKEND_DIR = ROOT_DIR / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

# Ensure isolated temporary environment for test execution
_TMP = tempfile.mkdtemp(prefix="medshield-sec-test-")
os.environ.setdefault("MEDSHIELD_DATA_DIR", _TMP)
os.environ.setdefault("MEDSHIELD_STORAGE_DIR", str(Path(_TMP) / "storage"))
os.environ.setdefault("MEDSHIELD_DATABASE_URL", f"sqlite:///{_TMP}/medshield_sec_test.db")
os.environ.setdefault("MEDSHIELD_SEED_DEMO", "0")
os.environ.setdefault("MEDSHIELD_SANDBOX", "0")

TEST_RESULTS = []


@pytest.fixture(scope="session", autouse=True)
def init_test_environment():
    """Initializes schema and seed accounts once per test session."""
    from medshield.storage.db import init_db
    from medshield.seed import seed_accounts

    init_db()
    seed_accounts()


@pytest.fixture(autouse=True)
def per_test_cleanup():
    """Resets sliding window rate limits before every test."""
    from medshield.security import alerts
    alerts.reset_limits()


@pytest.hookimpl(tryfirst=True, hookwrapper=True)
def pytest_runtest_makereport(item, call):
    outcome = yield
    report = outcome.get_result()
    if report.when == "call" or (report.when == "setup" and report.skipped):
        test_id = getattr(item.function, "test_id", item.name)
        category = getattr(item.function, "category", "General")
        status = "PASS" if report.passed else ("SKIPPED" if report.skipped else "FAIL")
        duration_ms = round(report.duration * 1000.0, 2)
        TEST_RESULTS.append({
            "test_id": test_id,
            "name": item.name,
            "category": category,
            "status": status,
            "duration_ms": duration_ms,
            "longrepr": str(report.longrepr) if report.failed else None
        })


def pytest_sessionfinish(session, exitstatus):
    """Outputs structured test execution results into reports/test-results/."""
    out_dir = ROOT_DIR / "reports" / "test-results"
    out_dir.mkdir(parents=True, exist_ok=True)

    passed = sum(1 for r in TEST_RESULTS if r["status"] == "PASS")
    failed = sum(1 for r in TEST_RESULTS if r["status"] == "FAIL")
    skipped = sum(1 for r in TEST_RESULTS if r["status"] == "SKIPPED")
    total = len(TEST_RESULTS)

    data = {
        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "summary": {
            "total": total,
            "passed": passed,
            "failed": failed,
            "skipped": skipped,
            "pass_rate": round(passed / total * 100.0, 1) if total else 0.0,
            "exit_code": exitstatus
        },
        "results": TEST_RESULTS
    }

    json_path = out_dir / "security_test_results.json"
    json_path.write_text(json.dumps(data, indent=2))

    # Generate Markdown Summary
    md_lines = [
        "# MEDSECURE — SECURITY TEST EXECUTION SUMMARY",
        f"**Execution Timestamp:** {data['timestamp']}  ",
        f"**Test Suite:** `tests/security/test.py`  ",
        f"**Total Executed:** {total} | **Passed:** {passed} | **Failed:** {failed} | **Skipped:** {skipped}  ",
        f"**Pass Rate:** {data['summary']['pass_rate']}%  ",
        "",
        "---",
        "",
        "## Test Execution Matrix",
        "",
        "| Test ID | Name | Category | Status | Duration (ms) |",
        "| :--- | :--- | :--- | :--- | :--- |"
    ]
    for r in TEST_RESULTS:
        md_lines.append(f"| `{r['test_id']}` | `{r['name']}` | {r['category']} | **{r['status']}** | {r['duration_ms']} ms |")

    md_lines.append("")
    md_lines.append("---")
    md_lines.append("*Report generated automatically by MedSecure security test harness.*")
    (out_dir / "SECURITY_TEST_SUMMARY.md").write_text("\n".join(md_lines))
