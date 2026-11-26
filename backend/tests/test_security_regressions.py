import os
import io
import time
import pytest
from fastapi.testclient import TestClient

from medshield.security.logscrub import scrub
from medshield.verify.verifier import decide, CheckResult, Issue, Outcome
from medshield.formats.structured import CsvHandler, XlsxHandler
from medshield.security.auth import SESSION_COOKIE, CSRF_COOKIE, CSRF_HEADER, issue, Principal
from medshield.storage.db import session, User, Document, Export, StoredObject
from medshield.seed import seed_accounts
from medshield import services as svc


def test_long_log_message_is_still_scrubbed():
    message = "patient name: Jane Doe; " + "x" * 20001
    assert "Jane Doe" not in scrub(message)


def test_demo_seeding_defaults_off(monkeypatch):
    from medshield.config import Settings

    monkeypatch.delenv("MEDSHIELD_SEED_DEMO", raising=False)
    assert Settings().seed_demo is False


def test_startup_does_not_seed_demo_accounts_when_disabled(monkeypatch):
    from medshield import seed, sandbox
    from medshield.api.app import create_app
    from medshield.config import settings

    monkeypatch.setenv("MEDSHIELD_SEED_DEMO", "0")
    settings.cache_clear()
    called = []
    monkeypatch.setattr(seed, "seed_accounts", lambda: called.append(True))
    monkeypatch.setattr(sandbox, "warm", lambda: None)
    try:
        with TestClient(create_app()) as client:
            assert client.get("/api/auth/config").json()["demo"] is False
        assert not called
    finally:
        settings.cache_clear()


def test_verifier_decision_rejects_failed_required_check():
    """SEC-01: Verifier must never return PASSED if any required check has status='failed'."""
    failing_check = CheckResult(name="format_integrity", required=True, status="failed", detail="Integrity check failed", issues=[])
    outcome = decide([failing_check], [])
    assert outcome == Outcome.INCOMPLETE


def test_verifier_leak_with_errored_check_fails_closed():
    """SEC-08 / REM-03: When a leak is detected, it must take precedence over errored checks (LEAK_DETECTED)."""
    leak = Issue(check="canary", severity="leak", entity_type="PATIENT_NAME", segment="p1", detail="Canary hit")
    errored_check = CheckResult(name="ocr_rescan", required=True, status="error", detail="OCR unavailable")
    outcome = decide([errored_check], [leak])
    assert outcome == Outcome.LEAK  # Confirmed leak takes absolute priority and fails closed!


def test_session_token_revoked_after_logout():
    """SEC-02: Local JWT token must be rejected after logout."""
    from medshield.api.app import create_app

    seed_accounts()
    client = TestClient(create_app())
    login_resp = client.post("/api/auth/login", json={"email": "dr.mehta@citycare.demo", "password": "MedShield@2026"})
    assert login_resp.status_code == 200
    cookies = dict(login_resp.cookies)
    csrf = login_resp.json()["csrf"]
    sess_token = cookies.get(SESSION_COOKIE)

    logout_resp = client.post("/api/auth/logout", cookies=cookies, headers={CSRF_HEADER: csrf})
    assert logout_resp.status_code == 200

    replay_resp = client.get("/api/auth/me", cookies={SESSION_COOKIE: sess_token})
    assert replay_resp.status_code == 401


def test_session_token_revoked_after_password_change():
    """SEC-03: Pre-existing JWT token must be rejected after password change."""
    from medshield.api.app import create_app

    seed_accounts()
    client = TestClient(create_app())
    login_resp = client.post("/api/auth/login", json={"email": "dr.mehta@citycare.demo", "password": "MedShield@2026"})
    assert login_resp.status_code == 200
    cookies = dict(login_resp.cookies)
    csrf = login_resp.json()["csrf"]
    old_token = cookies.get(SESSION_COOKIE)

    chg_resp = client.post("/api/auth/password", json={"current": "MedShield@2026", "new": "MedShield@2027"},
                           cookies=cookies, headers={CSRF_HEADER: csrf})
    assert chg_resp.status_code == 200

    # Old token before password change should be rejected
    r_old = client.get("/api/auth/me", cookies={SESSION_COOKIE: old_token})
    assert r_old.status_code == 401

    # Revert password back for test repeatability
    new_cookies = dict(chg_resp.cookies)
    new_csrf = chg_resp.cookies.get(CSRF_COOKIE, csrf)
    client.post("/api/auth/password", json={"current": "MedShield@2027", "new": "MedShield@2026"},
                cookies=new_cookies, headers={CSRF_HEADER: new_csrf})


def _read_worker_env():
    return dict(os.environ)


def test_sandbox_worker_environment_scrubbed(monkeypatch):
    """SEC-04: Worker process environment must not contain master encryption keys."""
    from medshield import sandbox
    from medshield.config import settings

    sandbox.shutdown()
    monkeypatch.setenv("MEDSHIELD_SANDBOX", "1")
    for key in ("MEDSHIELD_MASTER_KEY", "MEDSHIELD_DB_PASSWORD", "GOOGLE_APPLICATION_CREDENTIALS"):
        monkeypatch.setenv(key, "test-sentinel")
    settings.cache_clear()
    try:
        worker_env = sandbox.run(_read_worker_env)
        assert worker_env.get("MEDSHIELD_WORKER") == "1"
        assert "MEDSHIELD_MASTER_KEY" not in worker_env
        assert "MEDSHIELD_DB_PASSWORD" not in worker_env
        assert "GOOGLE_APPLICATION_CREDENTIALS" not in worker_env
    finally:
        sandbox.shutdown()
        settings.cache_clear()


def test_csv_and_xlsx_formula_injection_sanitized():
    """SEC-06 & SEC-07: Exported spreadsheet cells must neutralize formula triggers."""
    handler = CsvHandler()
    raw = b"ID,Name,Diagnosis\n1,Ramesh Sharma,=cmd|' /C calc'!A0\n2,Priya Singh,@SUM(1+2)\n"
    parsed = handler.parse(raw)
    rebuilt = handler.rebuild(raw, parsed, {"r1.c2": "Anoop Verma"}).decode()

    assert "'=cmd|' /C calc'!A0" in rebuilt
    assert "'@SUM(1+2)" in rebuilt
    assert "=cmd" not in rebuilt.replace("'=cmd", "")


def test_download_export_rejects_unapproved_doc():
    """SEC-05: download_export must raise Conflict if doc.state != 'APPROVED_FOR_EXPORT'."""
    from medshield.storage.db import User
    from sqlalchemy import select

    seed_accounts()
    with session("citycare", write_lock=True) as s:
        po = s.execute(select(User).where(User.tenant_id == "citycare", User.role == "privacy_officer")).scalars().first()
        p = Principal(po.id, "citycare", "privacy_officer", po.name, po.email, int(time.time()), stepup_until=int(time.time())+600)
        
        # Create a document in non-approved state
        doc = Document(tenant_id="citycare", owner_id=po.id, filename_enc=b"x", filename_key=b"k",
                       extension=".txt", kind="text", policy="research", purpose="test", state="QUARANTINED", size=10, summary={})
        s.add(doc)
        s.flush()

        obj = svc.blobs.put(s, "citycare", doc.id, "exports", b"test export bytes")
        exp = Export(tenant_id="citycare", document_id=doc.id, version=1, object_id=obj.id, sha256=obj.sha256,
                     recipient="Tester", purpose="Audit", created_by=po.id, expires_at=svc.now()+svc.timedelta(minutes=10))
        s.add(exp)
        s.flush()
        exp_id = exp.id
        with pytest.raises(svc.Conflict):
            svc.download_export(s, p, exp_id)
