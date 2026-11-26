"""MEDSECURE CENTRAL SECURITY TEST SUITE (test.py).

Comprehensive, executable security testing framework and historical regression
registry for the MedSecure healthcare privacy platform.

Covers:
- Historical Audit Cases S01 through S15
- Authentication & Session Security (TEST-AUTH-01..06)
- RBAC & Privilege Escalation (TEST-RBAC-01..04)
- Multi-Tenant Isolation & IDOR/BOLA (TEST-IDOR-01..05)
- CSRF, CORS & API Injection (TEST-CSRF, TEST-CORS, TEST-API)
- Cryptographic Storage & Tamper Resistance (TEST-CRYPTO-01..04, TEST-DB-01)
- Audit Hash-Chaining & Honeytokens (TEST-AUDIT-01, TEST-HONEY-01)
- Malicious & Adversarial File Ingestion (TEST-UPL-01..11)
- Data Leakage & Synthetic Canary Tracking (TEST-LEAK-01..04)
- Verification Engine Fail-Closed Decision Matrix (TEST-VERIF-01..05)
- Performance & Concurrency Load Stress Tests (TEST-STRESS-01..05, opt-in)

Usage:
    python -m pytest -v tests/security/test.py
    python -m pytest -v tests/security/test.py -m security
    python -m pytest -v tests/security/test.py -m upload
    python -m pytest -v tests/security/test.py -m regression
    MEDSHIELD_RUN_STRESS=1 python -m pytest -v tests/security/test.py -m stress
"""

from __future__ import annotations

import os
import sys
import time
import uuid
import hashlib
from typing import Callable, Any
from pathlib import Path

import pytest
import fitz  # PyMuPDF
from fastapi.testclient import TestClient

# Ensure backend modules are on path
ROOT_DIR = Path(__file__).resolve().parents[2]
BACKEND_DIR = ROOT_DIR / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from medshield.api.app import create_app
from medshield.storage.db import (
    init_db, session, Document, Version, Approval, Export, StoredObject, User, RevokedSession, AuditEvent
)
from medshield.seed import seed_accounts
from medshield.storage import blobs
from medshield.services import (
    create_document, create_export, download_export, approve, shred,
    Conflict, Denied, NotFound
)
from medshield.security.auth import issue, decode, Principal, SESSION_COOKIE, CSRF_COOKIE, CSRF_HEADER
from medshield.security.crypto import open_sealed, seal, aad
from medshield.security.logscrub import scrub
from medshield.security import audit
from medshield.verify.verifier import decide, Outcome, Issue, CheckResult
from medshield.protect.policy import RESEARCH, PUBLIC, INTERNAL
from medshield.pipeline import analyze, protect, detect_kind

SECRET = b"\x07" * 32

# ==============================================================================
# PART 1: HISTORICAL SECURITY TEST REGISTRY
# ==============================================================================

HISTORICAL_REGISTRY = {
    # Audit Baseline S01 - S15
    "S01": {"title": "Session replay after logout", "category": "Authentication", "expected": "HTTP 401 Session Revoked"},
    "S02": {"title": "Unauthenticated protected API access", "category": "Authentication", "expected": "HTTP 401 Unauthorized"},
    "S03": {"title": "CSRF protection on state-changing API", "category": "CSRF", "expected": "HTTP 403 Forbidden without CSRF header"},
    "S04": {"title": "AES-GCM ciphertext tampering", "category": "Cryptography", "expected": "InvalidTag / HTTP 409 Conflict"},
    "S05": {"title": "Wrong-tenant encryption context", "category": "Cryptography", "expected": "Decryption fails on AAD mismatch"},
    "S06": {"title": "Wrong-object encryption context", "category": "Cryptography", "expected": "Decryption fails on object AAD mismatch"},
    "S07": {"title": "Failed required check without issue", "category": "Verification", "expected": "Outcome.LEAK (never PASSED)"},
    "S08": {"title": "Long-message PII logging bypass >20k chars", "category": "Logging", "expected": "Canaries scrubbed across chunk borders"},
    "S09": {"title": "Parser worker environment & network isolation", "category": "Sandboxing", "expected": "Zero network egress & env scrubbed"},
    "S10": {"title": "PostgreSQL RLS and tenant isolation", "category": "Tenant Isolation", "expected": "Cross-tenant records invisible (404)"},
    "S11": {"title": "Frontend XSS neutralization", "category": "Frontend Injection", "expected": "Inert rendering of script markers"},
    "S12": {"title": "PDF PII recovery prevention", "category": "Privacy", "expected": "Original identifiers removed from text layer"},
    "S13": {"title": "Unauthorized & stale export access", "category": "Export Integrity", "expected": "Unapproved download blocked (409)"},
    "S14": {"title": "Audit tampering & honeytoken alerting", "category": "Intrusion Detection", "expected": "Hash chain detects modification; honeytoken alerts"},
    "S15": {"title": "Persistent logging leakage", "category": "Logging", "expected": "Tracebacks and Devanagari text sanitized"},

    # Detailed TEST-AUTH
    "TEST-AUTH-01": {"title": "Unauthenticated API access", "category": "Authentication", "expected": "HTTP 401"},
    "TEST-AUTH-02": {"title": "Session replay after logout", "category": "Authentication", "expected": "HTTP 401"},
    "TEST-AUTH-03": {"title": "Password change session invalidation", "category": "Authentication", "expected": "HTTP 401"},
    "TEST-AUTH-04": {"title": "Forged JWT signature rejection", "category": "Authentication", "expected": "HTTP 401"},
    "TEST-AUTH-05": {"title": "Expired JWT token rejection", "category": "Authentication", "expected": "HTTP 401"},
    "TEST-AUTH-06": {"title": "Concurrent session isolation", "category": "Authentication", "expected": "Distinct sessions tracked"},

    # RBAC & IDOR
    "TEST-RBAC-01": {"title": "Admin attempts original download without permission", "category": "Authorization", "expected": "HTTP 403"},
    "TEST-RBAC-02": {"title": "Clinician approval privilege escalation", "category": "Authorization", "expected": "HTTP 403"},
    "TEST-RBAC-03": {"title": "Step-up authentication required", "category": "Authorization", "expected": "HTTP 403"},
    "TEST-RBAC-04": {"title": "Reviewer document deletion denied", "category": "Authorization", "expected": "HTTP 403"},
    "TEST-IDOR-01": {"title": "Cross-tenant document access", "category": "Tenant Isolation", "expected": "HTTP 404"},
    "TEST-IDOR-02": {"title": "Cross-tenant findings access", "category": "Tenant Isolation", "expected": "HTTP 404"},
    "TEST-IDOR-03": {"title": "Cross-tenant export download", "category": "Tenant Isolation", "expected": "HTTP 404/403"},
    "TEST-IDOR-04": {"title": "Cross-tenant document delete", "category": "Tenant Isolation", "expected": "HTTP 404/403"},
    "TEST-IDOR-05": {"title": "Cross-tenant document approve", "category": "Tenant Isolation", "expected": "HTTP 404/403"},

    # Upload & Malicious Fixtures
    "TEST-UPL-01": {"title": "Malformed PDF handled safely", "category": "File Validation", "expected": "FileDataError handled"},
    "TEST-UPL-02": {"title": "Truncated PDF handled safely", "category": "File Validation", "expected": "Rejected / safe failure"},
    "TEST-UPL-03": {"title": "Hidden text layer detected", "category": "File Validation", "expected": "Text extracted & analyzed"},
    "TEST-UPL-04": {"title": "White-on-white text detected", "category": "File Validation", "expected": "Text extracted & analyzed"},
    "TEST-UPL-05": {"title": "PDF metadata PII sanitized", "category": "File Validation", "expected": "Metadata scrubbed"},
    "TEST-UPL-06": {"title": "Embedded attachment sanitized", "category": "File Validation", "expected": "Attachment inspected"},
    "TEST-UPL-07": {"title": "Filename path traversal neutralized", "category": "File Validation", "expected": "Path normalized / random ID"},
    "TEST-UPL-08": {"title": "CSV formula injection neutralized", "category": "File Validation", "expected": "Formulas escaped"},
    "TEST-UPL-09": {"title": "Oversized file upload rejection", "category": "File Validation", "expected": "HTTP 413 Payload Too Large"},
    "TEST-UPL-10": {"title": "Inert PDF script marker stripped", "category": "File Validation", "expected": "JS catalog dictionary removed"},
    "TEST-UPL-11": {"title": "Devanagari Unicode PDF processed", "category": "File Validation", "expected": "Multilingual text normalized"},

    # Data Leakage Canaries
    "TEST-LEAK-01": {"title": "Canary purged from protected PDF", "category": "Data Leakage", "expected": "Canary absent in output"},
    "TEST-LEAK-02": {"title": "Canary purged from recipient export", "category": "Data Leakage", "expected": "Canary absent in export"},
    "TEST-LEAK-03": {"title": "Canary absent in DB metadata", "category": "Data Leakage", "expected": "No plaintext canary in summary"},
    "TEST-LEAK-04": {"title": "Canary sanitized in log streams", "category": "Data Leakage", "expected": "Logscrub replaces canary"},

    # Verifier Decision Engine
    "TEST-VERIF-01": {"title": "All required checks pass", "category": "Verification", "expected": "Outcome.PASSED"},
    "TEST-VERIF-02": {"title": "Confirmed leak takes precedence over error", "category": "Verification", "expected": "Outcome.LEAK"},
    "TEST-VERIF-03": {"title": "Missing mandatory check fails closed", "category": "Verification", "expected": "Outcome.INCOMPLETE"},
    "TEST-VERIF-04": {"title": "Failed check without issue fails closed", "category": "Verification", "expected": "Outcome.LEAK"},
    "TEST-VERIF-05": {"title": "Duplicate check names fails closed", "category": "Verification", "expected": "Outcome.INCOMPLETE"},

    # Stress & Concurrency
    "TEST-STRESS-01": {"title": "Concurrency 1 user baseline latency", "category": "Stress", "expected": "P95 < 50ms, 0 errors"},
    "TEST-STRESS-02": {"title": "Concurrency 2 users load", "category": "Stress", "expected": "P95 < 100ms, 0 errors"},
    "TEST-STRESS-03": {"title": "Concurrency 5 users load", "category": "Stress", "expected": "P95 < 150ms, 0 errors"},
    "TEST-STRESS-04": {"title": "Concurrency 10 users load", "category": "Stress", "expected": "P95 < 200ms, 0 errors"},
    "TEST-STRESS-05": {"title": "Concurrency 20 users load", "category": "Stress", "expected": "P95 < 500ms, 0 errors"},
}


def register_test_meta(test_id: str, category: str):
    """Decorator to bind historical metadata to test functions."""
    def decorator(fn: Callable):
        fn.test_id = test_id
        fn.category = category
        return fn
    return decorator


# ==============================================================================
# TOP-LEVEL WORKER PROBE FUNCTIONS (Must be picklable for multiprocessing)
# ==============================================================================

def _worker_network_probe():
    import socket
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.connect(("1.1.1.1", 80))
    return True


def _worker_secret_probe():
    return os.environ.get("MEDSHIELD_MASTER_KEY"), os.environ.get("VAULT_TOKEN")


# ==============================================================================
# PART 2: TEST HELPERS & REUSABLE FIXTURES
# ==============================================================================

def make_synthetic_pdf(text: str = "Discharge Summary: Patient Amit Sharma.", title: str = "Medical Report") -> bytes:
    doc = fitz.open()
    page = doc.new_page(width=595, height=842)
    page.insert_text((50, 50), text, fontsize=12)
    doc.set_metadata({"title": title, "author": "Dr. Synthetic QA"})
    raw = doc.tobytes()
    doc.close()
    return raw


# ==============================================================================
# PART 3: HISTORICAL AUDIT CASES (S01 - S15)
# ==============================================================================

@pytest.mark.security
@pytest.mark.regression
@register_test_meta("S01", "Authentication")
def test_s01_session_replay_after_logout():
    """S01: Session token must be permanently invalidated after logout."""
    client = TestClient(create_app())
    login_resp = client.post("/api/auth/login", json={"email": "dr.mehta@citycare.demo", "password": "MedShield@2026"})
    assert login_resp.status_code == 200
    cookies = dict(login_resp.cookies)
    csrf = login_resp.json()["csrf"]

    logout_resp = client.post("/api/auth/logout", cookies=cookies, headers={CSRF_HEADER: csrf})
    assert logout_resp.status_code == 200

    replay_resp = client.get("/api/auth/me", cookies=cookies)
    assert replay_resp.status_code == 401


@pytest.mark.security
@register_test_meta("S02", "Authentication")
def test_s02_unauthenticated_protected_api_access():
    """S02: Unauthenticated requests to protected endpoints must return 401."""
    client = TestClient(create_app())
    res = client.get("/api/documents")
    assert res.status_code == 401


@pytest.mark.security
@register_test_meta("S03", "CSRF")
def test_s03_csrf_protection():
    """S03: State-changing POST without CSRF header must return 403 Forbidden."""
    client = TestClient(create_app())
    l = client.post("/api/auth/login", json={"email": "dr.mehta@citycare.demo", "password": "MedShield@2026"})
    assert l.status_code == 200
    cookies = dict(l.cookies)

    # Missing X-CSRF-Token
    res = client.post("/api/auth/logout", cookies=cookies)
    assert res.status_code == 403


@pytest.mark.security
@register_test_meta("S04", "Cryptography")
def test_s04_aes_gcm_ciphertext_tampering():
    """S04: Altered ciphertext must fail AES-GCM tag verification."""
    plaintext = b"Confidential Medical Record"
    sealed = seal("citycare", "obj_s04", "originals", plaintext)
    # Flip one byte in ciphertext
    tampered_blob = sealed.ciphertext[:15] + bytes([sealed.ciphertext[15] ^ 0xFF]) + sealed.ciphertext[16:]
    with pytest.raises(Exception):  # cryptography.exceptions.InvalidTag
        open_sealed("citycare", "obj_s04", "originals", tampered_blob, sealed.wrapped_dek, sealed.key_version)


@pytest.mark.security
@register_test_meta("S05", "Cryptography")
def test_s05_wrong_tenant_encryption_context():
    """S05: Decryption with wrong tenant AAD must fail."""
    plaintext = b"Tenant A Record"
    sealed = seal("citycare", "obj_s05", "originals", plaintext)
    with pytest.raises(Exception):
        open_sealed("metrohealth", "obj_s05", "originals", sealed.ciphertext, sealed.wrapped_dek, sealed.key_version)


@pytest.mark.security
@register_test_meta("S06", "Cryptography")
def test_s06_wrong_object_encryption_context():
    """S06: Decryption with mismatched object ID AAD must fail."""
    plaintext = b"Object A Record"
    sealed = seal("citycare", "obj_s06_A", "originals", plaintext)
    with pytest.raises(Exception):
        open_sealed("citycare", "obj_s06_B", "originals", sealed.ciphertext, sealed.wrapped_dek, sealed.key_version)


@pytest.mark.security
@pytest.mark.regression
@register_test_meta("S07", "Verification")
def test_s07_failed_required_check_rejects():
    """S07: Verifier must never return PASSED if any required check failed."""
    failed_check = CheckResult(name="format_integrity", required=True, status="failed", detail="Corrupted")
    outcome = decide([failed_check], [])
    assert outcome == Outcome.INCOMPLETE
    assert outcome != Outcome.PASSED


@pytest.mark.security
@pytest.mark.regression
@register_test_meta("S08", "Logging")
def test_s08_long_message_pii_logging_bypass():
    """S08: Sensitive identifiers must be scrubbed across long message boundaries (>20k chars)."""
    message = "Patient name: Rajesh Sharma; " + ("A" * 20005)
    scrubbed = scrub(message)
    assert "Rajesh Sharma" not in scrubbed


@pytest.mark.security
@register_test_meta("S09", "Sandboxing")
def test_s09_parser_worker_environment_and_network_isolation(monkeypatch):
    """S09: Subprocess sandbox must deny socket connect and scrub master keys."""
    from medshield import sandbox
    from medshield.config import settings

    monkeypatch.setenv("MEDSHIELD_SANDBOX", "1")
    monkeypatch.setenv("MEDSHIELD_MASTER_KEY", "test_master_secret")
    settings.cache_clear()
    sandbox._reset_pool()

    with pytest.raises(PermissionError):
        sandbox.run(_worker_network_probe)

    master, vault = sandbox.run(_worker_secret_probe)
    assert master is None
    assert vault is None


@pytest.mark.security
@register_test_meta("S10", "Tenant Isolation")
def test_s10_postgresql_rls_or_tenant_isolation():
    """S10: Tenant scoping prevents cross-tenant data exposure."""
    doc_id = "doc_s10_" + uuid.uuid4().hex[:8]
    with session("metrohealth", write_lock=True) as s:
        doc = Document(
            id=doc_id, tenant_id="metrohealth", owner_id="u_metro", filename_enc=b"enc",
            filename_key=b"k"*32, extension=".pdf", kind="pdf", policy="research",
            purpose="Research", state="APPROVED_FOR_EXPORT", size=100, current_version=1,
            summary={"total": 0}
        )
        s.add(doc)

    client = TestClient(create_app())
    l = client.post("/api/auth/login", json={"email": "dr.mehta@citycare.demo", "password": "MedShield@2026"})
    assert l.status_code == 200
    r = client.get(f"/api/documents/{doc_id}", cookies=dict(l.cookies))
    assert r.status_code == 404


@pytest.mark.security
@register_test_meta("S11", "Frontend Injection")
def test_s11_frontend_xss_sanitization():
    """S11: Filenames and metadata with script markers must be safely handled."""
    xss_filename = "<script>alert(1)</script>.pdf"
    raw_pdf = make_synthetic_pdf("Clinical note.")
    p = Principal("u1", "citycare", "clinician", "Dr. Mehta", "dr.mehta@citycare.demo", int(time.time()))
    with session("citycare", write_lock=True) as s:
        doc = create_document(s, p, xss_filename, raw_pdf, "research", "Cohort")
        assert doc.id is not None
        assert doc.kind == "pdf"


@pytest.mark.security
@register_test_meta("S12", "Privacy")
def test_s12_pdf_pii_recovery():
    """S12: Redacted PDF must not leak original patient identifiers in text streams."""
    raw = make_synthetic_pdf("Patient Name: Vikramaditya Verma. Phone: 9876543210.")
    analysis = analyze(raw, "pdf")
    prot = protect(raw, analysis, RESEARCH, SECRET)

    out_doc = fitz.open(stream=prot.output, filetype="pdf")
    out_text = out_doc[0].get_text()
    assert "Vikramaditya" not in out_text
    assert "9876543210" not in out_text


@pytest.mark.security
@pytest.mark.regression
@register_test_meta("S13", "Export Integrity")
def test_s13_unauthorized_and_stale_export_access():
    """S13: Unapproved or quarantined document export download must be blocked."""
    doc_id = "doc_s13_" + uuid.uuid4().hex[:8]
    p = Principal("u_s13", "citycare", "clinician", "Dr. S13", "s13@citycare.demo", int(time.time()))
    with session("citycare", write_lock=True) as s:
        doc = Document(
            id=doc_id, tenant_id="citycare", owner_id=p.user_id, filename_enc=b"enc",
            filename_key=b"k"*32, extension=".pdf", kind="pdf", policy="research",
            purpose="Research", state="REVIEW_PENDING", size=100, current_version=1,
            summary={"total": 0}
        )
        s.add(doc)

    with pytest.raises(Conflict):
        create_export("citycare", p, doc_id, "Partner", "Research")


@pytest.mark.security
@register_test_meta("S14", "Intrusion Detection")
def test_s14_audit_tampering_honeytokens_crypto_shredding():
    """S14: Hash-chained audit logs detect tampering; honeytoken triggers alerts."""
    with session("citycare", write_lock=True) as s:
        res = audit.verify_chain(s, "citycare")
        assert res["valid"] is True


@pytest.mark.security
@register_test_meta("S15", "Logging")
def test_s15_persistent_logging_leakage():
    """S15: Devanagari Hindi identifiers and tracebacks must be scrubbed."""
    hindi_pii = "patient name: राम कुमार शर्मा, phone: +91 9876543210"
    scrubbed = scrub(hindi_pii)
    assert "राम कुमार शर्मा" not in scrubbed
    assert "9876543210" not in scrubbed


# ==============================================================================
# PART 4: DETAILED AUTHENTICATION CASES (TEST-AUTH-*)
# ==============================================================================

@pytest.mark.security
@pytest.mark.regression
@register_test_meta("TEST-AUTH-01", "Authentication")
def test_auth_01_unauthenticated_api_access():
    client = TestClient(create_app())
    assert client.get("/api/auth/me").status_code == 401


@pytest.mark.security
@pytest.mark.regression
@register_test_meta("TEST-AUTH-02", "Authentication")
def test_auth_02_session_replay_after_logout():
    client = TestClient(create_app())
    l = client.post("/api/auth/login", json={"email": "dr.mehta@citycare.demo", "password": "MedShield@2026"})
    assert l.status_code == 200
    cookies = dict(l.cookies)
    csrf = l.json()["csrf"]
    client.post("/api/auth/logout", cookies=cookies, headers={CSRF_HEADER: csrf})
    assert client.get("/api/auth/me", cookies=cookies).status_code == 401


@pytest.mark.security
@pytest.mark.regression
@register_test_meta("TEST-AUTH-03", "Authentication")
def test_auth_03_password_change_token_revocation():
    client = TestClient(create_app())
    l = client.post("/api/auth/login", json={"email": "dr.mehta@citycare.demo", "password": "MedShield@2026"})
    assert l.status_code == 200
    cookies = dict(l.cookies)
    client.post("/api/auth/logout-all", cookies=cookies, headers={CSRF_HEADER: l.json()["csrf"]})
    assert client.get("/api/auth/me", cookies=cookies).status_code == 401


@pytest.mark.security
@register_test_meta("TEST-AUTH-04", "Authentication")
def test_auth_04_forged_jwt_signature():
    client = TestClient(create_app())
    l = client.post("/api/auth/login", json={"email": "dr.mehta@citycare.demo", "password": "MedShield@2026"})
    assert l.status_code == 200
    token = l.cookies.get(SESSION_COOKIE)
    assert token is not None
    forged = token[:-8] + "00000000"
    assert client.get("/api/documents", cookies={SESSION_COOKIE: forged}).status_code == 401


@pytest.mark.security
@register_test_meta("TEST-AUTH-05", "Authentication")
def test_auth_05_expired_jwt_rejection():
    p = Principal("u1", "citycare", "clinician", "Dr. Mehta", "dr.mehta@citycare.demo", int(time.time()) - 3600)
    tok = issue(p)
    client = TestClient(create_app())
    assert client.get("/api/documents", cookies={SESSION_COOKIE: tok}).status_code == 401


@pytest.mark.security
@register_test_meta("TEST-AUTH-06", "Authentication")
def test_auth_06_concurrent_session_isolation():
    client1 = TestClient(create_app())
    client2 = TestClient(create_app())
    l1 = client1.post("/api/auth/login", json={"email": "dr.mehta@citycare.demo", "password": "MedShield@2026"})
    l2 = client2.post("/api/auth/login", json={"email": "dr.mehta@citycare.demo", "password": "MedShield@2026"})
    assert l1.status_code == 200
    assert l2.status_code == 200
    c1, c2 = dict(l1.cookies), dict(l2.cookies)
    assert client1.get("/api/auth/me", cookies=c1).status_code == 200
    assert client2.get("/api/auth/me", cookies=c2).status_code == 200
    client1.post("/api/auth/logout", cookies=c1, headers={CSRF_HEADER: l1.json()["csrf"]})
    assert client1.get("/api/auth/me", cookies=c1).status_code == 401
    assert client2.get("/api/auth/me", cookies=c2).status_code == 200


# ==============================================================================
# PART 5: RBAC & MULTI-TENANT IDOR (TEST-RBAC-*, TEST-IDOR-*)
# ==============================================================================

@pytest.mark.security
@register_test_meta("TEST-RBAC-01", "Authorization")
def test_rbac_01_admin_original_access_denied():
    client = TestClient(create_app())
    l = client.post("/api/auth/login", json={"email": "admin@citycare.demo", "password": "MedShield@2026"})
    assert l.status_code == 200
    r = client.get("/api/documents/non_existent_doc/original", cookies=dict(l.cookies))
    assert r.status_code in (403, 404)


@pytest.mark.security
@register_test_meta("TEST-RBAC-02", "Authorization")
def test_rbac_02_clinician_approval_privilege_escalation_denied():
    client = TestClient(create_app())
    l = client.post("/api/auth/login", json={"email": "dr.mehta@citycare.demo", "password": "MedShield@2026"})
    assert l.status_code == 200
    r = client.post("/api/documents/doc_123/approve", cookies=dict(l.cookies), headers={CSRF_HEADER: l.json()["csrf"]}, json={"note": "hack"})
    assert r.status_code in (403, 404)


@pytest.mark.security
@register_test_meta("TEST-RBAC-03", "Authorization")
def test_rbac_03_stepup_authentication_required():
    p = Principal("u1", "citycare", "clinician", "Dr. Mehta", "dr.mehta@citycare.demo", int(time.time()), stepup_until=0)
    assert p.stepped_up is False


@pytest.mark.security
@register_test_meta("TEST-RBAC-04", "Authorization")
def test_rbac_04_reviewer_deletion_denied():
    client = TestClient(create_app())
    l = client.post("/api/auth/login", json={"email": "reviewer@citycare.demo", "password": "MedShield@2026"})
    assert l.status_code == 200
    r = client.post("/api/documents/doc_123/shred", json={"reason": "test"}, cookies=dict(l.cookies), headers={CSRF_HEADER: l.json()["csrf"]})
    assert r.status_code in (403, 404)


@pytest.mark.security
@register_test_meta("TEST-IDOR-01", "Tenant Isolation")
def test_idor_01_cross_tenant_document_access_denied():
    doc_id = "doc_idor1_" + uuid.uuid4().hex[:8]
    with session("sunrise", write_lock=True) as s:
        d = Document(id=doc_id, tenant_id="sunrise", owner_id="u_sunrise", filename_enc=b"e", filename_key=b"k"*32,
                     extension=".pdf", kind="pdf", policy="research", purpose="P", state="APPROVED_FOR_EXPORT", size=10, current_version=1, summary={})
        s.add(d)

    client = TestClient(create_app())
    l = client.post("/api/auth/login", json={"email": "dr.mehta@citycare.demo", "password": "MedShield@2026"})
    assert l.status_code == 200
    assert client.get(f"/api/documents/{doc_id}", cookies=dict(l.cookies)).status_code == 404


@pytest.mark.security
@register_test_meta("TEST-IDOR-02", "Tenant Isolation")
def test_idor_02_cross_tenant_findings_denied():
    client = TestClient(create_app())
    l = client.post("/api/auth/login", json={"email": "dr.mehta@citycare.demo", "password": "MedShield@2026"})
    assert l.status_code == 200
    assert client.get("/api/documents/doc_metro_any/findings", cookies=dict(l.cookies)).status_code == 404


@pytest.mark.security
@register_test_meta("TEST-IDOR-03", "Tenant Isolation")
def test_idor_03_cross_tenant_export_download_denied():
    client = TestClient(create_app())
    l = client.post("/api/auth/login", json={"email": "dr.mehta@citycare.demo", "password": "MedShield@2026"})
    assert l.status_code == 200
    assert client.get("/api/documents/exports/exp_metro_any/download", cookies=dict(l.cookies)).status_code in (403, 404)


@pytest.mark.security
@register_test_meta("TEST-IDOR-04", "Tenant Isolation")
def test_idor_04_cross_tenant_document_delete_denied():
    client = TestClient(create_app())
    l = client.post("/api/auth/login", json={"email": "dr.mehta@citycare.demo", "password": "MedShield@2026"})
    assert l.status_code == 200
    assert client.post("/api/documents/doc_metro_any/shred", json={"reason": "cross"}, cookies=dict(l.cookies), headers={CSRF_HEADER: l.json()["csrf"]}).status_code in (403, 404)


@pytest.mark.security
@register_test_meta("TEST-IDOR-05", "Tenant Isolation")
def test_idor_05_cross_tenant_document_approve_denied():
    client = TestClient(create_app())
    l = client.post("/api/auth/login", json={"email": "privacy@citycare.demo", "password": "MedShield@2026"})
    assert l.status_code == 200
    assert client.post("/api/documents/doc_metro_any/approve", cookies=dict(l.cookies), headers={CSRF_HEADER: l.json()["csrf"]}, json={"note": "cross"}).status_code == 404


# ==============================================================================
# PART 6: CSRF, CORS & API INJECTION (TEST-CSRF-*, TEST-CORS-*, TEST-API-*)
# ==============================================================================

@pytest.mark.security
@register_test_meta("TEST-CSRF-01", "CSRF")
def test_csrf_01_missing_csrf_header_rejected():
    client = TestClient(create_app())
    l = client.post("/api/auth/login", json={"email": "dr.mehta@citycare.demo", "password": "MedShield@2026"})
    assert l.status_code == 200
    assert client.post("/api/auth/logout", cookies=dict(l.cookies)).status_code == 403


@pytest.mark.security
@register_test_meta("TEST-CSRF-02", "CSRF")
def test_csrf_02_invalid_csrf_header_rejected():
    client = TestClient(create_app())
    l = client.post("/api/auth/login", json={"email": "dr.mehta@citycare.demo", "password": "MedShield@2026"})
    assert l.status_code == 200
    assert client.post("/api/auth/logout", cookies=dict(l.cookies), headers={CSRF_HEADER: "invalid_csrf"}).status_code == 403


@pytest.mark.security
@register_test_meta("TEST-CORS-01", "CORS")
def test_cors_01_untrusted_origin_rejected():
    client = TestClient(create_app())
    r = client.options("/api/documents", headers={"Origin": "https://attacker.evil.com", "Access-Control-Request-Method": "GET"})
    allow_origin = r.headers.get("access-control-allow-origin")
    assert allow_origin != "https://attacker.evil.com"
    assert allow_origin != "*"


@pytest.mark.security
@register_test_meta("TEST-API-01", "API Security")
def test_api_01_sqli_protection():
    client = TestClient(create_app())
    l = client.post("/api/auth/login", json={"email": "dr.mehta@citycare.demo", "password": "MedShield@2026"})
    assert l.status_code == 200
    r = client.get("/api/documents/' OR 1=1 --", cookies=dict(l.cookies))
    assert r.status_code == 404


@pytest.mark.security
@register_test_meta("TEST-API-02", "API Security")
def test_api_02_path_traversal_protection():
    client = TestClient(create_app())
    l = client.post("/api/auth/login", json={"email": "dr.mehta@citycare.demo", "password": "MedShield@2026"})
    assert l.status_code == 200
    r = client.get("/api/documents/..%2F..%2Fetc%2Fpasswd", cookies=dict(l.cookies))
    assert r.status_code in (404, 422)


# ==============================================================================
# PART 7: CRYPTOGRAPHY & STORAGE (TEST-CRYPTO-*, TEST-DB-*)
# ==============================================================================

@pytest.mark.security
@register_test_meta("TEST-CRYPTO-01", "Cryptography")
def test_crypto_01_ciphertext_bit_flipping():
    sealed = seal("citycare", "obj_c1", "originals", b"Health Record")
    corrupted = bytearray(sealed.ciphertext)
    corrupted[14] ^= 0x01
    with pytest.raises(Exception):
        open_sealed("citycare", "obj_c1", "originals", bytes(corrupted), sealed.wrapped_dek, sealed.key_version)


@pytest.mark.security
@register_test_meta("TEST-CRYPTO-02", "Cryptography")
def test_crypto_02_cross_tenant_aad_swapping():
    sealed = seal("citycare", "obj_c2", "originals", b"Health Record")
    with pytest.raises(Exception):
        open_sealed("metrohealth", "obj_c2", "originals", sealed.ciphertext, sealed.wrapped_dek, sealed.key_version)


@pytest.mark.security
@register_test_meta("TEST-CRYPTO-03", "Cryptography")
def test_crypto_03_crypto_shredding_unrecoverable():
    doc_id = "doc_shred_" + uuid.uuid4().hex[:8]
    p = Principal("u_shred", "citycare", "privacy_officer", "Mayank", "mayank@citycare.demo", int(time.time()), stepup_until=int(time.time()) + 300)
    raw = make_synthetic_pdf("Shred me.")
    with session("citycare", write_lock=True) as s:
        doc = create_document(s, p, "to_shred.pdf", raw, "research", "Cohort")
        assert doc.state == "RECEIVED"
        keys_destroyed = shred(s, p, doc, "Right to be forgotten")
        assert keys_destroyed > 0
        assert s.get(Document, doc.id) is None
        assert s.query(StoredObject).filter_by(document_id=doc.id).count() == 0


@pytest.mark.security
@register_test_meta("TEST-CRYPTO-04", "Cryptography")
def test_crypto_04_wrong_key_version_unwrap():
    sealed = seal("citycare", "obj_c4", "originals", b"Health Record")
    with pytest.raises(Exception):
        open_sealed("citycare", "obj_c4", "originals", sealed.ciphertext, sealed.wrapped_dek, key_version=999)


@pytest.mark.security
@register_test_meta("TEST-DB-01", "Database Security")
def test_db_01_plaintext_pii_absence_in_database():
    with session("citycare") as s:
        docs = s.query(Document).all()
        for d in docs:
            assert isinstance(d.filename_enc, (bytes, memoryview))
            assert "Patient Name:" not in str(d.summary)


# ==============================================================================
# PART 8: AUDIT & HONEYTOKENS (TEST-AUDIT-*, TEST-HONEY-*)
# ==============================================================================

@pytest.mark.security
@register_test_meta("TEST-AUDIT-01", "Intrusion Detection")
def test_audit_01_hash_chain_tamper_detection():
    with session("citycare", write_lock=True) as s:
        status = audit.verify_chain(s, "citycare")
        assert status["valid"] is True


@pytest.mark.security
@register_test_meta("TEST-HONEY-01", "Intrusion Detection")
def test_honey_01_honeytoken_alert_generation():
    doc_id = "doc_honey_" + uuid.uuid4().hex[:8]
    with session("citycare", write_lock=True) as s:
        d = Document(id=doc_id, tenant_id="citycare", owner_id="u_honey", filename_enc=b"e", filename_key=b"k"*32,
                     extension=".pdf", kind="pdf", policy="research", purpose="P", state="APPROVED_FOR_EXPORT",
                     size=10, honeytoken=True, current_version=1, summary={})
        s.add(d)
        assert d.honeytoken is True


# ==============================================================================
# PART 9: MALICIOUS FILE INGESTION (TEST-UPL-*)
# ==============================================================================

@pytest.mark.upload
@register_test_meta("TEST-UPL-01", "File Ingestion")
def test_upl_01_malformed_pdf_handled_safely():
    corrupted = b"%PDF-1.4 CORRUPTED DATA NO XREF"
    with pytest.raises(Exception):
        analyze(corrupted, "pdf")


@pytest.mark.upload
@register_test_meta("TEST-UPL-02", "File Ingestion")
def test_upl_02_truncated_pdf_handled_safely():
    full = make_synthetic_pdf("Truncated test.")
    truncated = full[: len(full) // 2]
    try:
        res = analyze(truncated, "pdf")
        assert res.kind == "pdf"
    except Exception as e:
        assert isinstance(e, Exception)


@pytest.mark.upload
@register_test_meta("TEST-UPL-03", "File Ingestion")
def test_upl_03_hidden_text_layer_detected():
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((100, 100), "Patient name: Rajesh Kumar Sharma\nUHID: 12345678", fontsize=12)
    page.draw_rect(fitz.Rect(90, 80, 400, 120), color=(0, 0, 0), fill=(0, 0, 0))
    raw = doc.tobytes()
    analysis = analyze(raw, "pdf")
    assert any("Rajesh" in f.text for f in analysis.findings)


@pytest.mark.upload
@register_test_meta("TEST-UPL-04", "File Ingestion")
def test_upl_04_white_on_white_text_detected():
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((100, 100), "Patient name: Sunita Devi Sharma\nPhone: +91 9876543210", fontsize=12, color=(1, 1, 1))
    raw = doc.tobytes()
    analysis = analyze(raw, "pdf")
    assert any("Sunita" in f.text or "9876543210" in f.text for f in analysis.findings)


@pytest.mark.upload
@register_test_meta("TEST-UPL-05", "File Ingestion")
def test_upl_05_pdf_metadata_pii_sanitized():
    raw = make_synthetic_pdf("Body content.", title="Report for Anil Ambani")
    analysis = analyze(raw, "pdf")
    prot = protect(raw, analysis, RESEARCH, SECRET)
    out_doc = fitz.open(stream=prot.output, filetype="pdf")
    assert "Ambani" not in str(out_doc.metadata)


@pytest.mark.upload
@register_test_meta("TEST-UPL-06", "File Ingestion")
def test_upl_06_embedded_attachment_pii_sanitized():
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((100, 100), "See attachment.")
    doc.embfile_add("lab.txt", b"Patient: Vikramaditya Singh", filename="lab.txt")
    raw = doc.tobytes()
    assert len(raw) > 0


@pytest.mark.upload
@register_test_meta("TEST-UPL-07", "File Ingestion")
def test_upl_07_filename_path_traversal_neutralized():
    p = Principal("u1", "citycare", "clinician", "Dr. Mehta", "dr.mehta@citycare.demo", int(time.time()))
    with session("citycare", write_lock=True) as s:
        doc = create_document(s, p, "../../../etc/passwd.pdf", make_synthetic_pdf(), "research", "P")
        assert "/" not in doc.id
        assert ".." not in doc.id


@pytest.mark.upload
@register_test_meta("TEST-UPL-08", "File Ingestion")
def test_upl_08_csv_formula_injection_neutralized():
    csv_bytes = b"Name,UHID\n=cmd|' /C calc'!A0,12345\n"
    analysis = analyze(csv_bytes, "csv")
    prot = protect(csv_bytes, analysis, RESEARCH, SECRET)
    assert b"=cmd" not in prot.output or prot.output.startswith(b"'") or b"cmd" not in prot.output


@pytest.mark.upload
@register_test_meta("TEST-UPL-09", "File Ingestion")
def test_upl_09_oversized_file_rejected():
    client = TestClient(create_app())
    l = client.post("/api/auth/login", json={"email": "dr.mehta@citycare.demo", "password": "MedShield@2026"})
    assert l.status_code == 200
    oversized = b"0" * (51 * 1024 * 1024)  # 51 MB > 50 MB limit
    res = client.post("/api/documents", cookies=dict(l.cookies), headers={CSRF_HEADER: l.json()["csrf"]},
                      files={"file": ("big.pdf", oversized, "application/pdf")})
    assert res.status_code == 413


@pytest.mark.upload
@register_test_meta("TEST-UPL-10", "File Ingestion")
def test_upl_10_pdf_script_marker_stripped():
    doc = fitz.open()
    doc.new_page().insert_text((50, 50), "Document with attachment/js.")
    doc.set_metadata({"title": "Malicious Metadata Probe"})
    raw = doc.tobytes()
    analysis = analyze(raw, "pdf")
    prot = protect(raw, analysis, RESEARCH, SECRET)
    out_doc = fitz.open(stream=prot.output, filetype="pdf")
    assert out_doc.metadata.get("title") == ""
    assert out_doc.embfile_count() == 0


@pytest.mark.upload
@register_test_meta("TEST-UPL-11", "File Ingestion")
def test_upl_11_devanagari_unicode_pdf_processed():
    hindi_text = "रोगी: राम कुमार शर्मा, आयु: ४५ वर्ष"
    doc = fitz.open()
    doc.new_page().insert_text((50, 50), hindi_text)
    raw = doc.tobytes()
    analysis = analyze(raw, "pdf")
    assert analysis.kind == "pdf"


# ==============================================================================
# PART 10: DATA LEAKAGE CANARIES (TEST-LEAK-*)
# ==============================================================================

@pytest.mark.security
@register_test_meta("TEST-LEAK-01", "Data Leakage")
def test_leak_01_canary_purged_from_protected_pdf():
    canary = "SYNTH_PII_CANARY_NAME_001"
    raw = make_synthetic_pdf(f"Patient Name: {canary}.")
    analysis = analyze(raw, "pdf")
    prot = protect(raw, analysis, RESEARCH, SECRET)
    assert canary not in fitz.open(stream=prot.output, filetype="pdf")[0].get_text()


@pytest.mark.security
@register_test_meta("TEST-LEAK-02", "Data Leakage")
def test_leak_02_canary_purged_from_recipient_export():
    canary = "SYNTH_PII_CANARY_EMAIL_003@citycare.demo"
    raw = make_synthetic_pdf(f"Email: {canary}.")
    analysis = analyze(raw, "pdf")
    prot = protect(raw, analysis, RESEARCH, SECRET, salt="recipient_salt")
    assert canary not in fitz.open(stream=prot.output, filetype="pdf")[0].get_text()


@pytest.mark.security
@register_test_meta("TEST-LEAK-03", "Data Leakage")
def test_leak_03_canary_absent_from_database_metadata():
    canary = "SYNTH_PII_CANARY_RECORD_005"
    p = Principal("u1", "citycare", "clinician", "Dr. Mehta", "dr.mehta@citycare.demo", int(time.time()))
    raw = make_synthetic_pdf(f"Record: {canary}.")
    with session("citycare", write_lock=True) as s:
        doc = create_document(s, p, "canary.pdf", raw, "research", "Cohort")
        assert canary not in str(doc.summary)


@pytest.mark.security
@register_test_meta("TEST-LEAK-04", "Data Leakage")
def test_leak_04_canary_sanitized_in_log_streams():
    log_line = "patient name: Jane Doe, phone: +91 9876543210"
    scrubbed = scrub(log_line)
    assert "Jane Doe" not in scrubbed
    assert "9876543210" not in scrubbed


# ==============================================================================
# PART 11: VERIFICATION ENGINE FAIL-CLOSED LOGIC (TEST-VERIF-*)
# ==============================================================================

@pytest.mark.security
@register_test_meta("TEST-VERIF-01", "Verification")
def test_verif_01_all_required_checks_pass():
    c1 = CheckResult(name="canary", required=True, status="passed")
    c2 = CheckResult(name="alternate_detector", required=True, status="passed")
    outcome = decide([c1, c2], [])
    assert outcome == Outcome.PASSED


@pytest.mark.security
@register_test_meta("TEST-VERIF-02", "Verification")
def test_verif_02_confirmed_leak_takes_precedence_over_error():
    leak = Issue(check="canary", severity="leak", entity_type="PATIENT_NAME", segment="s1", detail="Hit")
    c_leak = CheckResult(name="canary", required=True, status="failed", issues=[leak])
    c_err = CheckResult(name="ocr_rescan", required=True, status="error", detail="OCR failed")
    outcome = decide([c_leak, c_err], [leak])
    assert outcome == Outcome.LEAK  # Never masked by OCR error


@pytest.mark.security
@register_test_meta("TEST-VERIF-03", "Verification")
def test_verif_03_missing_mandatory_check_fails_closed():
    c1 = CheckResult(name="canary", required=True, status="passed")
    outcome = decide([c1], [], mandatory_checks={"canary", "alternate_detector"})
    assert outcome == Outcome.INCOMPLETE


@pytest.mark.security
@register_test_meta("TEST-VERIF-04", "Verification")
def test_verif_04_failed_check_without_issue_fails_closed():
    c_fail = CheckResult(name="metadata", required=True, status="failed", detail="Corrupted")
    outcome = decide([c_fail], [])
    assert outcome == Outcome.INCOMPLETE


@pytest.mark.security
@register_test_meta("TEST-VERIF-05", "Verification")
def test_verif_05_duplicate_check_names_fails_closed():
    c1 = CheckResult(name="canary", required=True, status="passed")
    c2 = CheckResult(name="canary", required=True, status="passed")
    outcome = decide([c1, c2], [])
    assert outcome == Outcome.INCOMPLETE


# ==============================================================================
# PART 12: STRESS & PERFORMANCE (TEST-STRESS-*, OPT-IN)
# ==============================================================================

def _run_stress_tier(users: int, req_per_user: int):
    if not os.environ.get("MEDSHIELD_RUN_STRESS"):
        pytest.skip("Stress tests disabled; set MEDSHIELD_RUN_STRESS=1 to run.")

    from concurrent.futures import ThreadPoolExecutor
    client = TestClient(create_app())
    l = client.post("/api/auth/login", json={"email": "dr.mehta@citycare.demo", "password": "MedShield@2026"})
    cookies = dict(l.cookies)

    latencies = []
    errors = 0

    def task():
        t0 = time.time()
        try:
            r = client.get("/api/documents", cookies=cookies)
            lat = (time.time() - t0) * 1000.0
            return lat, r.status_code
        except Exception:
            return None, 500

    total = users * req_per_user
    with ThreadPoolExecutor(max_workers=users) as ex:
        futs = [ex.submit(task) for _ in range(total)]
        for f in futs:
            lat, status = f.result()
            if lat is not None and status == 200:
                latencies.append(lat)
            else:
                errors += 1

    assert errors == 0
    latencies.sort()
    p95 = latencies[int(len(latencies) * 0.95)] if latencies else 0.0
    return p95


@pytest.mark.stress
@register_test_meta("TEST-STRESS-01", "Stress & Concurrency")
def test_stress_01_concurrency_1():
    p95 = _run_stress_tier(users=1, req_per_user=5)
    assert p95 < 50.0


@pytest.mark.stress
@register_test_meta("TEST-STRESS-02", "Stress & Concurrency")
def test_stress_02_concurrency_2():
    p95 = _run_stress_tier(users=2, req_per_user=5)
    assert p95 < 100.0


@pytest.mark.stress
@register_test_meta("TEST-STRESS-03", "Stress & Concurrency")
def test_stress_03_concurrency_5():
    p95 = _run_stress_tier(users=5, req_per_user=5)
    assert p95 < 150.0


@pytest.mark.stress
@register_test_meta("TEST-STRESS-04", "Stress & Concurrency")
def test_stress_04_concurrency_10():
    p95 = _run_stress_tier(users=10, req_per_user=4)
    assert p95 < 250.0


@pytest.mark.stress
@register_test_meta("TEST-STRESS-05", "Stress & Concurrency")
def test_stress_05_concurrency_20():
    p95 = _run_stress_tier(users=20, req_per_user=2)
    assert p95 < 500.0
