"""Phase 3 Verification Engine Security Tests (REM-03).

Test matrix:
1. Leak plus OCR error -> LEAK (never masked)
2. Leak plus skipped check -> LEAK
3. Failed check without issue -> INCOMPLETE (never PASSED)
4. Failed check with issue -> LEAK
5. Missing required check -> INCOMPLETE
6. Duplicate check -> INCOMPLETE
7. Unknown / malformed status -> INCOMPLETE
8. Malformed check response / empty checks -> INCOMPLETE
9. All checks successful with zero blocking findings -> PASSED
10. Review finding -> HITL
"""

import pytest
from medshield.verify.verifier import decide, CheckResult, Issue, Outcome


def test_1_leak_plus_ocr_error():
    """Confirmed PII leak must NEVER be hidden by an OCR or infrastructure failure."""
    ocr_err = CheckResult(name="ocr_rescan", required=True, status="error", detail="Tesseract not found")
    leak_issue = Issue(check="canary", severity="leak", entity_type="PATIENT_NAME", segment="s1", detail="Exact match")
    canary_check = CheckResult(name="canary", required=True, status="failed", issues=[leak_issue])
    
    # Even though ocr_rescan has status="error", the leak MUST take priority!
    outcome = decide([canary_check, ocr_err], [leak_issue])
    assert outcome == Outcome.LEAK


def test_2_leak_plus_skipped_check():
    """Confirmed PII leak must NEVER be hidden by a skipped required check."""
    skipped_check = CheckResult(name="ocr_rescan", required=True, status="skipped", detail="Skipped by config")
    leak_issue = Issue(check="alternate", severity="leak", entity_type="AADHAAR", segment="s2", detail="Aadhaar found")
    alt_check = CheckResult(name="alternate_detector", required=True, status="failed", issues=[leak_issue])
    
    outcome = decide([alt_check, skipped_check], [leak_issue])
    assert outcome == Outcome.LEAK


def test_3_failed_check_without_issue():
    """A failed required check without an associated issue MUST NOT return PASSED."""
    failed_check = CheckResult(name="format_integrity", required=True, status="failed", detail="Byte corruption detected")
    outcome = decide([failed_check], [])
    assert outcome == Outcome.INCOMPLETE
    assert outcome != Outcome.PASSED


def test_4_failed_check_with_issue():
    leak_issue = Issue(check="metadata", severity="leak", entity_type="METADATA", segment="doc", detail="Author leak")
    meta_check = CheckResult(name="metadata", required=True, status="failed", issues=[leak_issue])
    outcome = decide([meta_check], [leak_issue])
    assert outcome == Outcome.LEAK


def test_5_missing_required_check():
    """Mandatory check missing must return INCOMPLETE."""
    c1 = CheckResult(name="canary", required=True, status="passed")
    # alternate_detector is missing
    outcome = decide([c1], [], mandatory_checks={"canary", "alternate_detector"})
    assert outcome == Outcome.INCOMPLETE


def test_6_duplicate_check_results():
    """Duplicate check names (e.g. forged or replayed) must return INCOMPLETE."""
    c1 = CheckResult(name="canary", required=True, status="passed")
    c2 = CheckResult(name="canary", required=True, status="passed")
    outcome = decide([c1, c2], [])
    assert outcome == Outcome.INCOMPLETE


def test_7_unknown_status():
    """Unknown check status must return INCOMPLETE."""
    c = CheckResult(name="canary", required=True, status="unknown_bypass")
    outcome = decide([c], [])
    assert outcome == Outcome.INCOMPLETE


def test_8_empty_or_malformed_checks():
    """Empty check list must return INCOMPLETE."""
    assert decide([], []) == Outcome.INCOMPLETE


def test_9_all_required_checks_successful():
    """Every mandatory check completed with zero findings returns PASSED."""
    c1 = CheckResult(name="canary", required=True, status="passed")
    c2 = CheckResult(name="alternate_detector", required=True, status="passed")
    c3 = CheckResult(name="ocr_rescan", required=True, status="passed")
    outcome = decide([c1, c2, c3], [], mandatory_checks={"canary", "alternate_detector", "ocr_rescan"})
    assert outcome == Outcome.PASSED


def test_10_human_review_finding():
    """Review findings with all checks passed must route to HITL."""
    review_issue = Issue(check="alternate", severity="review", entity_type="PERSON", segment="s3", detail="Low confidence")
    c1 = CheckResult(name="canary", required=True, status="passed")
    c2 = CheckResult(name="alternate_detector", required=True, status="passed", issues=[review_issue])
    outcome = decide([c1, c2], [review_issue])
    assert outcome == Outcome.HITL
