"""End-to-end API workflow and security controls."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from medshield.security import alerts

SAMPLES = Path(__file__).resolve().parents[2] / "samples"
PW = "MedShield@2026"


@pytest.fixture(scope="module")
def app():
    from medshield.api.app import create_app
    from medshield.seed import seed_accounts

    with TestClient(create_app()) as c:
        seed_accounts()  # Explicitly opt into synthetic accounts in this isolated test database.
        yield c


class User:
    def __init__(self, app, email):
        self.c = TestClient(app.app)
        r = self.c.post("/api/auth/login", json={"email": email, "password": PW})
        assert r.status_code == 200, r.text
        self.csrf = r.json()["csrf"]
        self.me = r.json()["user"]

    def get(self, url, **kw):
        return self.c.get(url, **kw)

    def post(self, url, **kw):
        return self.c.post(url, headers={"x-csrf-token": self.csrf}, **kw)

    def step_up(self):
        r = self.post("/api/auth/step-up", json={"password": PW})
        assert r.status_code == 200
        self.csrf = r.json()["csrf"]


@pytest.fixture(autouse=True)
def _limits():
    alerts.reset_limits()


def upload(u, name, policy="research"):
    r = u.post("/api/documents", files={"file": (name, (SAMPLES / name).read_bytes())},
               data={"policy": policy, "purpose": "test"})
    assert r.status_code == 202, r.text
    return r.json()["id"]


def test_login_cookies_are_httponly_and_strict(app):
    c = TestClient(app.app)
    r = c.post("/api/auth/login", json={"email": "dr.mehta@citycare.demo", "password": PW})
    cookie = r.headers.get("set-cookie", "").lower()
    assert "ms_session=" in cookie and "httponly" in cookie and "samesite=strict" in cookie
    assert r.headers["cache-control"] == "no-store" and "default-src 'self'" in r.headers["content-security-policy"]


def test_me_fetches_identity_and_tenant_in_one_query(app):
    from sqlalchemy import event
    from medshield.storage.db import engine

    user = User(app, "dr.mehta@citycare.demo")
    statements = []
    def capture(_conn, _cursor, statement, _parameters, _context, _executemany):
        if statement.lstrip().upper().startswith("SELECT"):
            statements.append(statement)
    event.listen(engine(), "before_cursor_execute", capture)
    try:
        response = user.get("/api/auth/me")
    finally:
        event.remove(engine(), "before_cursor_execute", capture)
    assert response.status_code == 200
    assert response.json()["user"]["tenant_name"]
    assert "list_documents" in response.json()["permissions"]
    assert len(statements) == 1


def test_local_logout_rejects_copied_session_after_step_up(app):
    from uuid import uuid4

    client = TestClient(app.app)
    password = "Browser-secure-2026"
    r = client.post("/api/auth/signup", json={"organisation": "Test Hospital", "name": "Test Person",
                                                  "email": f"{uuid4().hex}@example.test", "password": password})
    assert r.status_code == 201, r.text
    saved = client.cookies.get("ms_session")
    r = client.post("/api/auth/step-up", json={"password": password}, headers={"x-csrf-token": r.json()["csrf"]})
    assert r.status_code == 200
    stepped_up = client.cookies.get("ms_session")
    assert client.post("/api/auth/logout", headers={"x-csrf-token": r.json()["csrf"]}).status_code == 200
    for token in (saved, stepped_up):
        copied = TestClient(app.app)
        copied.cookies.set("ms_session", token)
        assert copied.get("/api/auth/me").status_code == 401
        assert copied.get("/api/documents/overview").status_code == 401


def test_wrong_password_and_lockout(app):
    c = TestClient(app.app)
    codes = [c.post("/api/auth/login", json={"email": "reviewer@citycare.demo", "password": "nope"}).status_code for _ in range(7)]
    assert codes[0] == 401 and 429 in codes


def test_csrf_required_for_state_changes(app):
    u = User(app, "dr.mehta@citycare.demo")
    r = u.c.post("/api/analyze", json={"text": "Name: Ravi Kumar"})  # no CSRF header
    assert r.status_code == 403


def test_playground_returns_findings_and_verified_output(app):
    u = User(app, "dr.mehta@citycare.demo")
    r = u.post("/api/analyze", json={"text": (SAMPLES / "discharge_summary.txt").read_text(encoding="utf-8"), "policy": "research"})
    assert r.status_code == 200
    body = r.json()
    assert body["verification"]["outcome"] == "PASSED_REQUIRED_CHECKS"
    assert "Sharma" not in body["output"] and any(f["entity_type"] == "AADHAAR" for f in body["findings"])


def test_full_workflow_review_approve_export_trace(app, monkeypatch):
    doc = User(app, "dr.mehta@citycare.demo")
    rev = User(app, "reviewer@citycare.demo")
    po = User(app, "privacy@citycare.demo")

    doc_id = upload(doc, "discharge_summary.txt")
    d = doc.get(f"/api/documents/{doc_id}").json()
    assert d["state"] == "REVIEW_PENDING" and d["pending_review"] > 0

    # the reviewer sees it in their queue and decides every pending finding
    queued = next(x for x in rev.get("/api/reviews").json() if x["id"] == doc_id)
    assert queued["pending"] == d["pending_review"]
    all_queue = rev.get("/api/reviews").json()
    assert rev.get("/api/reviews/count").json()["count"] == len(all_queue)
    first_page = rev.get("/api/reviews/page?limit=1&offset=0").json()
    assert first_page["items"] == all_queue[:1]
    assert first_page["has_more"] == (len(all_queue) > 1)
    assert rev.get("/api/reviews/page?limit=101").status_code == 422
    assert doc.get("/api/reviews/count").status_code == 403
    assert doc.get("/api/reviews/page").status_code == 403
    rev.step_up()
    fs = rev.get(f"/api/documents/{doc_id}/findings").json()["findings"]
    pending = [f for f in fs if f["review"] == "pending"]
    decisions = [{"finding_id": f["id"], "decision": "confirm"} for f in pending]
    r = rev.post(f"/api/reviews/{doc_id}/decisions", json={"decisions": decisions, "note": "checked"})
    assert r.status_code == 200 and r.json()["pending"] == 0

    d = doc.get(f"/api/documents/{doc_id}").json()
    assert d["state"] == "AWAITING_APPROVAL", d["state_reason"]
    assert d["verification"]["outcome"] == "PASSED_REQUIRED_CHECKS"

    # separation of duties: an uploader cannot approve; a privacy officer can
    assert doc.post(f"/api/documents/{doc_id}/approve", json={}).status_code == 403
    r = po.post(f"/api/documents/{doc_id}/approve", json={"note": "ok for cohort"})
    assert r.status_code == 200 and r.json()["sha256"]

    # fingerprinted export for a named recipient
    r = doc.post(f"/api/documents/{doc_id}/exports", json={"recipient": "Research Team B", "purpose": "cohort"})
    assert r.status_code == 200 and r.json()["fingerprinted"]
    exp_id = r.json()["id"]
    data = doc.get(f"/api/documents/exports/{exp_id}/download")
    assert data.status_code == 200 and b"Sharma" not in data.content
    assert data.headers["cache-control"] == "no-store"

    # a different recipient gets different surrogates
    r2 = doc.post(f"/api/documents/{doc_id}/exports", json={"recipient": "External Partner", "purpose": "audit"})
    other = doc.get(f"/api/documents/exports/{r2.json()['id']}/download").content
    assert other != data.content

    # leak tracing: the leaked file points back to its recipient
    t = po.post("/api/security/trace", json={"text": data.content.decode()}).json()["candidates"]
    assert t and t[0]["recipient"] == "Research Team B"
    traced_file = po.post("/api/security/trace/file", files={"file": ("export.txt", data.content)})
    assert traced_file.status_code == 200
    assert traced_file.json()["candidates"][0]["export_id"] == exp_id
    assert traced_file.json()["candidates"][0]["exact_file_match"] is True

    # A spreadsheet containing the leaked text must be parsed as a workbook,
    # rather than decoded as the bytes of its ZIP container.
    from io import BytesIO
    from openpyxl import Workbook
    workbook = Workbook()
    workbook.active.append(["content"])
    workbook.active.append([data.content.decode()])
    buffer = BytesIO()
    workbook.save(buffer)
    traced_sheet = po.post("/api/security/trace/file", files={"file": ("leak.xlsx", buffer.getvalue())})
    assert traced_sheet.status_code == 200
    assert traced_sheet.json()["candidates"][0]["recipient"] == "Research Team B"
    assert traced_sheet.json()["candidates"][0]["exact_file_match"] is False

    # A failing recipient-specific verification returns a safe conflict, not a
    # server error, and does not create an export or expose issue contents.
    from medshield import services as svc
    original_run = svc.sandbox.run
    def failing_verification(fn, *args, **kwargs):
        ctx, versions = original_run(fn, *args, **kwargs)
        number, output, report, actions = versions[-1]
        report = {"outcome": "HITL_REQUIRED", "checks": [
            {"name": "hidden_text", "status": "failed", "issues": 2, "detail": "private-test-value"}]}
        versions[-1] = (number, output, report, actions)
        return ctx, versions
    monkeypatch.setattr(svc.sandbox, "run", failing_verification)
    before = len(doc.get(f"/api/documents/{doc_id}").json()["exports"])
    blocked = doc.post(f"/api/documents/{doc_id}/exports", json={"recipient": "Another team", "purpose": "test"})
    assert blocked.status_code == 409
    assert blocked.json()["detail"]["verification"]["checks"] == [{"name": "hidden_text", "status": "failed", "issues": 2}]
    assert "private-test-value" not in blocked.text
    assert len(doc.get(f"/api/documents/{doc_id}").json()["exports"]) == before


def test_unapproved_documents_cannot_be_exported(app):
    doc = User(app, "dr.mehta@citycare.demo")
    doc_id = upload(doc, "patient_bundle.fhir.json", policy="internal")
    r = doc.post(f"/api/documents/{doc_id}/exports", json={"recipient": "TPA desk"})
    assert r.status_code == 409


def test_original_download_needs_step_up_and_admin_cannot(app):
    doc = User(app, "dr.mehta@citycare.demo")
    doc_id = upload(doc, "registry_messy.csv")
    po = User(app, "privacy@citycare.demo")
    assert po.get(f"/api/documents/{doc_id}/original").status_code == 403
    po.step_up()
    assert po.get(f"/api/documents/{doc_id}/original").status_code == 200
    admin = User(app, "admin@citycare.demo")
    assert admin.get(f"/api/documents/{doc_id}/original").status_code == 403
    assert admin.get(f"/api/documents/{doc_id}/findings").status_code == 403


def test_other_tenant_cannot_see_document(app):
    doc = User(app, "dr.mehta@citycare.demo")
    doc_id = upload(doc, "discharge_summary.txt")
    other = User(app, "dr.kulkarni@sunrise.demo")
    assert other.get(f"/api/documents/{doc_id}").status_code == 404
    assert all(d["id"] != doc_id for d in other.get("/api/documents").json())
    for user in (doc, other):
        records = user.get("/api/documents").json()
        overview = user.get("/api/documents/overview").json()
        assert sum(state["count"] for state in overview["states"].values()) == len(records)
        for state in {record["state"] for record in records}:
            assert overview["states"][state]["count"] == sum(record["state"] == state for record in records)
        assert {record["id"] for record in overview["recent"]}.issubset({record["id"] for record in records})
        assert len(overview["recent"]) == min(7, len(records))
    assert doc_id not in {row["id"] for row in other.get("/api/documents/overview").json()["recent"]}


def test_overview_bounded_for_many_documents(app):
    from uuid import uuid4
    from sqlalchemy import event
    from medshield.security.auth import Principal
    from medshield.storage.db import engine, session
    from medshield import services as svc

    c = TestClient(app.app)
    signup = c.post("/api/auth/signup", json={"organisation": "Overview Test", "name": "Test User",
                    "email": f"{uuid4().hex}@example.test", "password": "Browser-secure-2026"})
    assert signup.status_code == 201
    user = signup.json()["user"]
    p = Principal(user["id"], user["tenant"], user["role"], user["name"], user["email"], 0)
    with session(p.tenant_id, write_lock=True) as s:
        for index in range(20):
            document = svc.create_document(s, p, f"synthetic-{index}.txt", b"Synthetic test record", "research", "test")
            if index == 0:
                document.state = "REVIEW_PENDING"
    full = c.get("/api/documents")
    statements = []
    def capture(_conn, _cursor, statement, _parameters, _context, _executemany):
        if "documents" in statement.lower():
            statements.append(statement)
    event.listen(engine(), "before_cursor_execute", capture)
    try:
        overview = c.get("/api/documents/overview")
    finally:
        event.remove(engine(), "before_cursor_execute", capture)
    assert full.status_code == overview.status_code == 200
    assert len(full.json()) == 20
    assert len(overview.json()["recent"]) == 7
    assert len(statements) == 1
    assert sum(state["count"] for state in overview.json()["states"].values()) == 20
    assert overview.json()["states"]["REVIEW_PENDING"]["count"] == 1
    assert overview.json()["states"]["REVIEW_PENDING"]["first_id"] in {row["id"] for row in full.json() if row["state"] == "REVIEW_PENDING"}
    print(f"Synthetic 20-document response sizes: list={len(full.content)} bytes, overview={len(overview.content)} bytes")


def test_unassigned_reviewer_and_other_clinician_denied(app):
    doc = User(app, "dr.mehta@citycare.demo")
    doc_id = upload(doc, "discharge_summary.txt")
    auditor = User(app, "auditor@citycare.demo")
    assert auditor.get(f"/api/documents/{doc_id}/findings").status_code == 403
    assert auditor.get(f"/api/documents/{doc_id}/source").status_code == 403


def test_crypto_shred_makes_document_unreadable(app):
    doc = User(app, "dr.mehta@citycare.demo")
    doc_id = upload(doc, "discharge_summary.txt")
    po = User(app, "privacy@citycare.demo")
    assert po.post(f"/api/documents/{doc_id}/shred", json={"reason": "erasure request"}).status_code == 403
    po.step_up()
    r = po.post(f"/api/documents/{doc_id}/shred", json={"reason": "erasure request"})
    assert r.status_code == 200 and r.json()["keys_destroyed"] >= 2
    # gone from the workspace entirely; keys and ciphertext destroyed; the audit trail keeps the deletion
    assert po.get(f"/api/documents/{doc_id}").status_code == 404
    assert po.get(f"/api/documents/{doc_id}/original").status_code == 404
    from medshield.storage.db import AuditEvent, StoredObject, session

    with session("citycare") as s:
        assert s.query(StoredObject).filter_by(document_id=doc_id).count() == 0
        assert s.query(AuditEvent).filter_by(target=doc_id, action="document.delete").count() == 1


def test_audit_chain_verifies_and_detects_tampering(app):
    from medshield.storage.db import AuditEvent, session

    auditor = User(app, "auditor@citycare.demo")
    assert auditor.get("/api/security/audit/verify").json()["valid"] is True
    with session("citycare") as s:
        ev = s.query(AuditEvent).filter_by(tenant_id="citycare").order_by(AuditEvent.seq).first()
        ev.outcome = "tampered"
    res = auditor.get("/api/security/audit/verify").json()
    assert res["valid"] is False and res["broken_at"] == 1
    with session("citycare") as s:
        ev = s.query(AuditEvent).filter_by(tenant_id="citycare").order_by(AuditEvent.seq).first()
        ev.outcome = "success"


def test_honeytoken_access_raises_alert(app):
    from medshield import services as svc
    from medshield.security.auth import Principal
    from medshield.storage.db import User as U, session

    with session("citycare") as s:
        po = s.query(U).filter_by(email="privacy@citycare.demo").one()
        p = Principal(po.id, "citycare", "privacy_officer", po.name, po.email, 0)
        decoy = svc.create_document(s, p, "vip.txt", b"Patient Name: Decoy Person Mob: 9810077123", "research", "decoy",
                                    honeytoken=True)
        decoy_id = decoy.id
    svc.process("citycare", decoy_id)
    u = User(app, "privacy@citycare.demo")
    u.step_up()
    assert u.get(f"/api/documents/{decoy_id}/findings").status_code == 200
    al = u.get("/api/security/alerts").json()
    assert any(a["rule"] == "honeytoken_access" and a["target"] == decoy_id for a in al)
    assert u.get("/api/security/alerts/count").json()["count"] == sum(not a["acknowledged"] for a in al)
    alert = next(a for a in al if not a["acknowledged"])
    assert u.post(f"/api/security/alerts/{alert['id']}/ack").status_code == 200
    remaining = u.get("/api/security/alerts").json()
    assert u.get("/api/security/alerts/count").json()["count"] == sum(not a["acknowledged"] for a in remaining)
    assert User(app, "dr.mehta@citycare.demo").get("/api/security/alerts/count").status_code == 403


def test_breach_drill_finds_no_plaintext(app):
    doc = User(app, "dr.mehta@citycare.demo")
    upload(doc, "discharge_summary.txt")
    po = User(app, "privacy@citycare.demo")
    r = po.post("/api/security/breach-drill", json={"probe": "Sharma"}).json()
    assert r["total_hits"] == 0 and r["encrypted_files"] > 0


def test_audit_details_are_scrubbed(app):
    from medshield.security.audit import record
    from medshield.storage.db import session

    with session("citycare") as s:
        ev = record(s, "citycare", "x", "system", "test.event", "", note="call 9876543210 for Patient Name: Ram Sharma")
        assert "9876543210" not in str(ev.details) and "Ram Sharma" not in str(ev.details)


# ------------------------------------------------------------- accounts


def _signup(app, email, org="Asha Clinic Varanasi", name="Kavya Iyer", password="Strong-pass-2026", sample=False):
    c = TestClient(app.app)
    r = c.post("/api/auth/signup", json={"organisation": org, "name": name, "email": email, "password": password,
                                          "sample_data": sample})
    return c, r


def test_signup_creates_isolated_workspace(app):
    c, r = _signup(app, "kavya@ashaclinic.example")
    assert r.status_code == 201, r.text
    me = c.get("/api/auth/me").json()["user"]
    assert me["role"] == "privacy_officer" and me["tenant_name"] == "Asha Clinic Varanasi"
    # brand-new workspace sees none of the demo hospital's documents
    assert c.get("/api/documents").json() == []
    # duplicate email is refused
    _, r2 = _signup(app, "kavya@ashaclinic.example")
    assert r2.status_code == 409


@pytest.mark.parametrize("pw,why", [("short1", "10 characters"), ("onlyletterspassword", "letters and numbers"),
                                    ("kavya.test-2026x", "email")])
def test_signup_password_policy(app, pw, why):
    _, r = _signup(app, "kavya.test@ashaclinic.example", password=pw)
    assert r.status_code == 422 and why in r.json()["detail"]


def test_team_management_and_immediate_revocation(app):
    owner, _ = _signup(app, "owner@sunrise-lab.example", org="Sunrise Lab")
    csrf = owner.cookies.get("ms_csrf")
    r = owner.post("/api/users", headers={"x-csrf-token": csrf},
                   json={"name": "Ravi Menon", "email": "ravi@sunrise-lab.example", "role": "reviewer"})
    assert r.status_code == 201 and r.json()["temporary_password"]
    temp, uid = r.json()["temporary_password"], r.json()["user"]["id"]
    member = TestClient(app.app)
    assert member.post("/api/auth/login", json={"email": "ravi@sunrise-lab.example", "password": temp}).status_code == 200
    assert member.get("/api/auth/me").json()["user"]["role"] == "reviewer"
    # cannot change your own role
    me_id = owner.get("/api/auth/me").json()["user"]["id"]
    assert owner.post(f"/api/users/{me_id}", headers={"x-csrf-token": csrf}, json={"role": "auditor"}).status_code == 409
    # deactivation takes effect on the very next request, without waiting for the session to expire
    owner.post(f"/api/users/{uid}", headers={"x-csrf-token": csrf}, json={"active": False})
    assert member.get("/api/auth/me").status_code == 401
    # clinicians cannot manage the team
    doc = User(app, "dr.mehta@citycare.demo")
    assert doc.get("/api/users").status_code == 403


def test_change_password(app):
    c, _ = _signup(app, "pw@change.example", org="Change Co")
    csrf = c.cookies.get("ms_csrf")
    bad = c.post("/api/auth/password", headers={"x-csrf-token": csrf}, json={"current": "wrong", "new": "Another-pass-99"})
    assert bad.status_code == 401
    ok = c.post("/api/auth/password", headers={"x-csrf-token": csrf}, json={"current": "Strong-pass-2026", "new": "Another-pass-99"})
    assert ok.status_code == 200
    assert TestClient(app.app).post("/api/auth/login", json={"email": "pw@change.example", "password": "Another-pass-99"}).status_code == 200


def test_signup_with_samples_lets_founder_run_full_flow(app):
    import time

    c, r = _signup(app, "founder@demo-hospital.example", org="Demo Hospital", sample=True)
    assert r.status_code == 201
    for _ in range(60):
        docs = c.get("/api/documents").json()
        if len(docs) >= 6 and not any(d["state"] in ("RECEIVED", "PROCESSING", "PROTECTING") for d in docs):
            break
        time.sleep(1)
    names = {d["name"] for d in docs}
    assert "discharge_summary.txt" in names
    approvable = [d for d in docs if d["state"] == "AWAITING_APPROVAL" and d["owner"] == "Sample data"]
    assert approvable, [(d["name"], d["state"], d["owner"]) for d in docs]
    csrf = c.cookies.get("ms_csrf")
    assert c.post(f"/api/documents/{approvable[0]['id']}/approve", headers={"x-csrf-token": csrf}, json={}).status_code == 200


def test_audit_chain_survives_concurrent_writers(app):
    """Regression: two threads appending at once used to claim the same position in the chain."""
    import threading

    from medshield.security.audit import record, verify_chain
    from medshield.storage.db import session

    def burst(n):
        for i in range(n):
            with session("sunrise") as s:
                record(s, "sunrise", "load", "system", "test.concurrent", str(i))

    threads = [threading.Thread(target=burst, args=(15,)) for _ in range(8)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    with session("sunrise") as s:
        res = verify_chain(s, "sunrise")
    assert res["valid"] is True and res["pending"] == 0 and res["events"] >= 120


def test_new_workspace_is_empty_and_solo_friendly(app):
    """A brand-new user sees no data, can approve their own upload and open originals without re-prompts."""
    import time

    c, r = _signup(app, "solo@fresh-clinic.example", org="Fresh Clinic")
    csrf = c.cookies.get("ms_csrf")
    h = {"x-csrf-token": csrf}
    assert c.get("/api/documents").json() == []
    ws = c.get("/api/workspace").json()
    assert ws["documents"] == 0 and ws["dual_control"] is False and ws["stepup_required"] is False
    r = c.post("/api/documents", headers=h, files={"file": ("note.txt", b"Patient Name: Kiran Rao  Mob: 9876501234\nKiran ji stable.")},
               data={"policy": "public", "purpose": "case report"})
    doc_id = r.json()["id"]
    for _ in range(30):
        d = c.get(f"/api/documents/{doc_id}").json()
        if d["state"] not in ("RECEIVED", "PROCESSING", "PROTECTING"):
            break
        time.sleep(0.3)
    if d["state"] == "REVIEW_PENDING":
        fs = c.get(f"/api/documents/{doc_id}/findings").json()["findings"]
        c.post(f"/api/reviews/{doc_id}/decisions", headers=h,
               json={"decisions": [{"finding_id": f["id"], "decision": "confirm"} for f in fs if f["review"] == "pending"]})
        time.sleep(1)
        d = c.get(f"/api/documents/{doc_id}").json()
    assert d["state"] == "AWAITING_APPROVAL" and d["can"]["approve"] and d["needs_stepup"] is False
    assert c.post(f"/api/documents/{doc_id}/approve", headers=h, json={}).status_code == 200
    assert c.get(f"/api/documents/{doc_id}/original").status_code == 200  # no password re-prompt in a solo workspace
    # turning two-person approval on applies immediately
    c.post("/api/workspace", headers=h, json={"dual_control": True, "stepup_required": True})
    assert c.get(f"/api/documents/{doc_id}/original").status_code == 403


def test_samples_are_opt_in_and_removable(app):
    import time

    c, _ = _signup(app, "explorer@sample-clinic.example", org="Sample Clinic")
    h = {"x-csrf-token": c.cookies.get("ms_csrf")}
    assert c.get("/api/workspace").json()["sample_documents"] == 0
    assert c.post("/api/workspace/samples", headers=h).status_code == 202
    for _ in range(60):
        if c.get("/api/workspace").json()["sample_documents"] >= 6:
            break
        time.sleep(0.5)
    assert c.get("/api/workspace").json()["sample_documents"] >= 6
    assert all(d["name"] != "vip_admission_note.txt" for d in c.get("/api/documents").json())  # no decoy for customers
    time.sleep(2)
    r = c.post("/api/workspace/samples/remove", headers=h)
    assert r.status_code == 200 and r.json()["removed"] >= 6
    assert c.get("/api/documents").json() == []


def _headers(c):
    return {"x-csrf-token": c.cookies.get("ms_csrf")}


def test_settings_validate_normalized_names_and_enforce_roles(app):
    c, r = _signup(app, "settings@controls.example")
    assert r.status_code == 201
    for name in ("    ", " x "):
        assert c.post("/api/workspace", headers=_headers(c), json={"name": name}).status_code == 422
    r = c.post("/api/workspace", headers=_headers(c), json={"name": "  New   Clinic  "})
    assert r.status_code == 200 and r.json()["name"] == "New Clinic"
    assert c.get("/api/auth/me").json()["user"]["tenant_name"] == "New Clinic"
    for email in ("dr.mehta@citycare.demo", "reviewer@citycare.demo", "auditor@citycare.demo"):
        member = User(app, email)
        for path, body in (("/api/workspace", {"dual_control": False}),
                           ("/api/workspace/samples", {}), ("/api/workspace/samples/remove", {})):
            assert member.post(path, json=body).status_code == 403
    assert c.get("/api/workspace").json()["dual_control"] is False
    assert User(app, "privacy@citycare.demo").get("/api/workspace").json()["dual_control"] is True
    _, invalid = _signup(app, "empty@name.example", org="  ")
    assert invalid.status_code == 422


def test_password_policy_covers_original_segments_findings_and_pages(app):
    c, _ = _signup(app, "originals@controls.example")
    ids = []
    for name in ("discharge_summary.txt", "discharge_summary.pdf"):
        r = c.post("/api/documents", headers=_headers(c), files={"file": (name, (SAMPLES / name).read_bytes())})
        assert r.status_code == 202
        ids.append(r.json()["id"])
    text, pdf = ids
    paths = [f"/api/documents/{text}/source", f"/api/documents/{text}/findings",
             f"/api/documents/{text}/original", f"/api/documents/{pdf}/versions/0/pages/1.png"]
    assert all(c.get(path).status_code == 200 for path in paths)
    assert c.post("/api/workspace", headers=_headers(c), json={"stepup_required": True}).status_code == 200
    assert all(c.get(path).status_code == 403 for path in paths)
    assert c.post(f"/api/documents/{text}/shred", headers=_headers(c), json={}).status_code == 403
    assert c.post("/api/auth/step-up", headers=_headers(c), json={"password": "Strong-pass-2026"}).status_code == 200
    assert all(c.get(path).status_code == 200 for path in paths)
    assert c.get("/api/security/audit/verify").json()["valid"] is True
    assert c.post(f"/api/documents/{text}/shred", headers=_headers(c), json={}).status_code == 200
    assert c.get(f"/api/documents/{text}").status_code == 404


def test_assigned_reviewer_can_unlock_review_but_not_download_original(app):
    clinician = User(app, "dr.mehta@citycare.demo")
    doc_id = upload(clinician, "discharge_summary.txt")
    reviewer = User(app, "reviewer@citycare.demo")
    path = f"/api/documents/{doc_id}/source"
    assert reviewer.get(path).status_code == 403
    reviewer.step_up()
    assert reviewer.get(path).status_code == 200
    assert reviewer.get(f"/api/documents/{doc_id}/original").status_code == 403
    unrelated = User(app, "dr.kulkarni@sunrise.demo")
    unrelated.step_up()
    assert unrelated.get(path).status_code == 404
    officer = User(app, "privacy@citycare.demo")
    r = officer.post("/api/users", json={"name": "Unassigned Reviewer", "email": "unassigned@review.example", "role": "reviewer"})
    assert r.status_code == 201
    other = TestClient(app.app)
    assert other.post("/api/auth/login", json={"email": "unassigned@review.example", "password": r.json()["temporary_password"]}).status_code == 200
    assert other.get(path).status_code == 403
    assert other.post(f"/api/reviews/{doc_id}/decisions", headers=_headers(other), json={}).status_code == 403
    assert other.post(f"/api/reviews/{doc_id}/confirm-all-checked", headers=_headers(other), json={"expected_version": 0, "expected_finding_ids": ["not-assigned"]}).status_code == 403
    assert other.post(f"/api/reviews/{doc_id}/redact-flags-checked", headers=_headers(other), json={"expected_version": 1, "expected_sha256": "0" * 64}).status_code == 403
    assert other.post(f"/api/reviews/{doc_id}/retry-checked", headers=_headers(other), json={"expected_version": 0, "expected_state": "QUARANTINED", "expected_updated_at": "2026-01-01T00:00:00"}).status_code == 403
    assert other.post(f"/api/reviews/{doc_id}/resolve", headers=_headers(other), json={"action": "redact"}).status_code == 403
    assert other.post(f"/api/documents/{doc_id}/reprocess", headers=_headers(other)).status_code == 403


def test_two_person_setting_blocks_owner_and_allows_another_officer(app):
    c, _ = _signup(app, "release@controls.example")
    r = c.post("/api/documents", headers=_headers(c), files={"file": ("record.txt", b"No identifiers in this record.")})
    doc_id = r.json()["id"]
    assert c.get(f"/api/documents/{doc_id}").json()["state"] == "AWAITING_APPROVAL"
    assert c.post("/api/workspace", headers=_headers(c), json={"dual_control": True}).status_code == 200
    assert c.get(f"/api/documents/{doc_id}").json()["can"]["approve"] is False
    assert c.post(f"/api/documents/{doc_id}/approve", headers=_headers(c), json={}).status_code == 403
    version = c.get(f"/api/documents/{doc_id}").json()["current_version"]
    assert c.post(f"/api/documents/{doc_id}/approve-checked", headers=_headers(c), json={"expected_version": version}).status_code == 403
    r = c.post("/api/users", headers=_headers(c), json={"name": "Another Officer", "email": "approver@controls.example", "role": "privacy_officer"})
    assert r.status_code == 201
    officer = TestClient(app.app)
    assert officer.post("/api/auth/login", json={"email": "approver@controls.example", "password": r.json()["temporary_password"]}).status_code == 200
    assert officer.post(f"/api/documents/{doc_id}/approve", headers=_headers(officer), json={}).status_code == 200


def test_checked_approval_requires_the_selected_version(app):
    from medshield.storage.db import Document, session

    c, _ = _signup(app, "batch-version@controls.example")
    r = c.post("/api/documents", headers=_headers(c), files={"file": ("record.txt", b"No identifiers in this record.")})
    assert r.status_code == 202
    doc_id = r.json()["id"]
    document = c.get(f"/api/documents/{doc_id}").json()
    assert document["state"] == "AWAITING_APPROVAL"
    version = document["current_version"]
    tenant_id = c.get("/api/auth/me").json()["user"]["tenant"]

    assert c.post(f"/api/documents/{doc_id}/approve-checked", headers=_headers(c), json={}).status_code == 422
    # The version changes after the caller captured its snapshot.
    with session(tenant_id, write_lock=True) as s:
        s.get(Document, doc_id).current_version = version + 1
    mismatch = c.post(f"/api/documents/{doc_id}/approve-checked", headers=_headers(c), json={"expected_version": version})
    assert mismatch.status_code == 409
    assert c.get(f"/api/documents/{doc_id}").json()["state"] == "AWAITING_APPROVAL"
    with session(tenant_id, write_lock=True) as s:
        doc = s.get(Document, doc_id)
        doc.current_version = version
        doc.state = "REVIEW_PENDING"
    assert c.post(f"/api/documents/{doc_id}/approve-checked", headers=_headers(c), json={"expected_version": version}).status_code == 409
    with session(tenant_id, write_lock=True) as s:
        s.get(Document, doc_id).state = "AWAITING_APPROVAL"
    approved = c.post(f"/api/documents/{doc_id}/approve-checked", headers=_headers(c), json={"expected_version": version})
    assert approved.status_code == 200 and approved.json()["version"] == version
    assert c.get(f"/api/documents/{doc_id}").json()["state"] == "APPROVED_FOR_EXPORT"


def test_bulk_review_checks_snapshot_stepup_and_verifier_flags(app):
    from medshield.storage.db import Document, FindingRow, session

    c, _ = _signup(app, "batch-review@controls.example")
    upload_response = c.post("/api/documents", headers=_headers(c),
                             files={"file": ("discharge_summary.txt", (SAMPLES / "discharge_summary.txt").read_bytes())})
    assert upload_response.status_code == 202
    doc_id = upload_response.json()["id"]
    doc = c.get(f"/api/documents/{doc_id}").json()
    assert doc["state"] == "REVIEW_PENDING" and doc["pending_review"] > 0
    tenant_id = c.get("/api/auth/me").json()["user"]["tenant"]
    manifest = c.get("/api/reviews/confirm-all-manifest").json()
    target = next(item for item in manifest["items"] if item["id"] == doc_id)
    body = {"expected_version": target["version"], "expected_finding_ids": target["finding_ids"]}

    assert c.post("/api/workspace", headers=_headers(c), json={"stepup_required": True}).status_code == 200
    assert c.get("/api/reviews/confirm-all-manifest").status_code == 403
    assert c.post(f"/api/reviews/{doc_id}/confirm-all-checked", headers=_headers(c), json=body).status_code == 403
    assert c.post("/api/auth/step-up", headers=_headers(c), json={"password": "Strong-pass-2026"}).status_code == 200
    assert c.get("/api/reviews/confirm-all-manifest").status_code == 200

    with session(tenant_id, write_lock=True) as s:
        s.get(FindingRow, target["finding_ids"][0]).review = "rejected"
    assert c.post(f"/api/reviews/{doc_id}/confirm-all-checked", headers=_headers(c), json=body).status_code == 409
    with session(tenant_id, write_lock=True) as s:
        s.get(FindingRow, target["finding_ids"][0]).review = "pending"
        s.get(Document, doc_id).state = "HITL_PENDING"
    assert not c.get("/api/reviews/confirm-all-manifest").json()["items"]
    assert c.post(f"/api/reviews/{doc_id}/confirm-all-checked", headers=_headers(c), json=body).status_code == 409
    with session(tenant_id, write_lock=True) as s:
        s.get(Document, doc_id).state = "REVIEW_PENDING"
    result = c.post(f"/api/reviews/{doc_id}/confirm-all-checked", headers=_headers(c), json=body)
    assert result.status_code == 200 and result.json()["changed"] == len(target["finding_ids"])
    assert c.get(f"/api/documents/{doc_id}").json()["state"] != "REVIEW_PENDING"
    assert c.post(f"/api/reviews/{doc_id}/confirm-all-checked", headers=_headers(c), json=body).status_code == 409


def test_bulk_flag_redaction_checks_version_before_and_after_processing(app, monkeypatch):
    from medshield import services
    from medshield.storage.db import Document, Version, session
    from sqlalchemy import select

    c, _ = _signup(app, "batch-flags@controls.example")
    response = c.post("/api/documents", headers=_headers(c), files={"file": ("note.txt", b"No identifiers in this record.")})
    doc_id = response.json()["id"]
    tenant_id = c.get("/api/auth/me").json()["user"]["tenant"]
    with session(tenant_id, write_lock=True) as s:
        doc = s.get(Document, doc_id)
        doc.state = "HITL_PENDING"
        ver = s.execute(select(Version).where(Version.document_id == doc_id, Version.number == doc.current_version)).scalar_one()
        ver.report = {"outcome": "HITL_REQUIRED", "checks": [], "issues": [{"check": "test", "severity": "review", "entity_type": "PATIENT_NAME", "segment": "body"}]}
    manifest = c.get("/api/reviews/confirm-all-manifest").json()
    target = next(item for item in manifest["flagged"] if item["id"] == doc_id)
    body = {"expected_version": target["version"], "expected_sha256": target["sha256"]}
    stale = dict(body, expected_sha256="0" * 64)
    assert c.post(f"/api/reviews/{doc_id}/redact-flags-checked", headers=_headers(c), json=stale).status_code == 409

    report = {"outcome": "PASSED_REQUIRED_CHECKS", "coverage": 1.0, "checks": [], "issues": []}
    def concurrent_change(*_args):
        with session(tenant_id, write_lock=True) as s:
            s.get(Document, doc_id).state = "AWAITING_APPROVAL"
        return b"protected output", report, []
    monkeypatch.setattr(services, "job_resolve", concurrent_change)
    from medshield import sandbox
    monkeypatch.setattr(sandbox, "run", lambda fn, *args: fn(*args))
    assert c.post(f"/api/reviews/{doc_id}/redact-flags-checked", headers=_headers(c), json=body).status_code == 409
    with session(tenant_id, write_lock=True) as s:
        doc = s.get(Document, doc_id)
        assert doc.current_version == target["version"]
        doc.state = "HITL_PENDING"
    monkeypatch.setattr(services, "job_resolve", lambda *_args: (b"protected output", report, []))
    result = c.post(f"/api/reviews/{doc_id}/redact-flags-checked", headers=_headers(c), json=body)
    assert result.status_code == 200 and result.json()["version"] == target["version"] + 1
    assert result.json()["state"] == "AWAITING_APPROVAL"
    assert c.post(f"/api/reviews/{doc_id}/redact-flags-checked", headers=_headers(c), json=body).status_code == 409


@pytest.mark.parametrize(("blocked_state", "expected_state", "handler"), [
    ("QUARANTINED", "PROCESSING", "process"),
    ("VERIFICATION_INCOMPLETE", "PROTECTING", "protect_stage"),
])
def test_bulk_retry_keeps_blocked_records_checked(app, monkeypatch, blocked_state, expected_state, handler):
    from medshield import services
    from medshield.storage.db import Document, session

    c, _ = _signup(app, f"batch-retry-{handler}@controls.example")
    uploaded = c.post("/api/documents", headers=_headers(c), files={"file": ("note.txt", b"No identifiers in this record.")})
    assert uploaded.status_code == 202
    doc_id = uploaded.json()["id"]
    tenant_id = c.get("/api/auth/me").json()["user"]["tenant"]
    with session(tenant_id, write_lock=True) as s:
        s.get(Document, doc_id).state = blocked_state
    manifest = c.get("/api/reviews/confirm-all-manifest").json()
    target = next(item for item in manifest["retries"] if item["id"] == doc_id)
    body = {"expected_state": target["state"], "expected_version": target["version"], "expected_updated_at": target["updated_at"]}
    stale = dict(body, expected_version=target["version"] + 1)
    assert c.post(f"/api/reviews/{doc_id}/retry-checked", headers=_headers(c), json=stale).status_code == 409
    assert c.post(f"/api/reviews/{doc_id}/retry-checked", headers=_headers(c), json=dict(body, expected_updated_at="2000-01-01T00:00:00")).status_code == 409
    assert c.get(f"/api/documents/{doc_id}").json()["state"] == blocked_state
    assert c.post("/api/workspace", headers=_headers(c), json={"stepup_required": True}).status_code == 200
    assert c.post(f"/api/reviews/{doc_id}/retry-checked", headers=_headers(c), json=body).status_code == 403
    assert c.post("/api/auth/step-up", headers=_headers(c), json={"password": "Strong-pass-2026"}).status_code == 200

    called = []
    monkeypatch.setattr(services, handler, lambda *args: called.append(args))
    result = c.post(f"/api/reviews/{doc_id}/retry-checked", headers=_headers(c), json=body)
    assert result.status_code == 202 and result.json()["reprocessing"] is True
    assert len(called) == 1
    assert c.get(f"/api/documents/{doc_id}").json()["state"] == expected_state
    assert c.post(f"/api/reviews/{doc_id}/retry-checked", headers=_headers(c), json=body).status_code == 409


@pytest.mark.parametrize("blocked_state", ["QUARANTINED", "VERIFICATION_INCOMPLETE"])
def test_bulk_retry_reprocesses_a_synthetic_record(app, blocked_state):
    from medshield.storage.db import Document, session

    c, _ = _signup(app, f"batch-retry-workflow-{blocked_state.lower()}@controls.example")
    uploaded = c.post("/api/documents", headers=_headers(c), files={"file": ("note.txt", b"No identifiers in this record.")})
    assert uploaded.status_code == 202
    doc_id = uploaded.json()["id"]
    tenant_id = c.get("/api/auth/me").json()["user"]["tenant"]
    with session(tenant_id, write_lock=True) as s:
        s.get(Document, doc_id).state = blocked_state
    target = next(item for item in c.get("/api/reviews/confirm-all-manifest").json()["retries"] if item["id"] == doc_id)
    body = {"expected_state": target["state"], "expected_version": target["version"], "expected_updated_at": target["updated_at"]}
    result = c.post(f"/api/reviews/{doc_id}/retry-checked", headers=_headers(c), json=body)
    assert result.status_code == 202
    assert c.get(f"/api/documents/{doc_id}").json()["state"] == "AWAITING_APPROVAL"


def test_multiple_csv_records_can_be_verified_and_approved_independently(app):
    c, _ = _signup(app, "folder-csv-workflow@controls.example")
    ids = []
    for name, content in (("one.csv", b"reading,unit\n37,celsius\n"), ("two.csv", b"reading,unit\n70,bpm\n")):
        response = c.post("/api/documents", headers=_headers(c), files={"file": (name, content, "text/csv")})
        assert response.status_code == 202
        doc_id = response.json()["id"]
        document = c.get(f"/api/documents/{doc_id}").json()
        assert document["state"] == "AWAITING_APPROVAL"
        result = c.post(f"/api/documents/{doc_id}/approve-checked", headers=_headers(c), json={"expected_version": document["current_version"]})
        assert result.status_code == 200
        assert c.get(f"/api/documents/{doc_id}").json()["state"] == "APPROVED_FOR_EXPORT"
        ids.append(doc_id)
    assert len(set(ids)) == 2


def test_sample_reservation_cancellation_and_real_upload_preservation(app, monkeypatch):
    from medshield import seed
    pending = []

    class DeferredThread:
        def __init__(self, *, target, args, **kwargs):
            self.target, self.args = target, args

        def start(self):
            pending.append((self.target, self.args))

    monkeypatch.setattr(seed, "Thread", DeferredThread)
    c, _ = _signup(app, "samples-race@controls.example")
    r = c.post("/api/documents", headers=_headers(c), files={"file": ("real.txt", b"No identifiers here.")})
    real_id = r.json()["id"]
    assert c.post("/api/workspace/samples", headers=_headers(c)).status_code == 202
    assert c.get("/api/workspace").json()["samples_loading"] is True
    assert c.post("/api/workspace/samples", headers=_headers(c)).status_code == 409
    assert c.post("/api/workspace/samples/remove", headers=_headers(c)).status_code == 200
    target, args = pending.pop()
    target(*args)
    assert [d["id"] for d in c.get("/api/documents").json()] == [real_id]
    assert c.post("/api/workspace/samples", headers=_headers(c)).status_code == 202
    target, args = pending.pop()
    target(*args)
    assert c.get("/api/workspace").json()["sample_documents"] == 6
    assert c.get("/api/workspace").json()["samples_loading"] is False
    assert c.post("/api/workspace/samples/remove", headers=_headers(c)).json()["removed"] == 6
    assert [d["id"] for d in c.get("/api/documents").json()] == [real_id]
    assert c.get("/api/security/audit/verify").json()["valid"] is True


def test_delete_during_protection_does_not_recreate_blobs_or_rows(app, monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event
    from medshield import services as svc
    from medshield.storage.db import Document, FindingRow, StoredObject, Version, session

    c, _ = _signup(app, "delete-race@controls.example")
    doc_id = c.post("/api/documents", headers=_headers(c), files={"file": ("note.txt", (SAMPLES / "discharge_summary.txt").read_bytes())}).json()["id"]
    tenant = c.get("/api/auth/me").json()["user"]["tenant"]
    entered, release = Event(), Event()
    run = svc.sandbox.run

    def delayed(fn, *args):
        if fn is svc.job_protect:
            entered.set()
            assert release.wait(15)
        return run(fn, *args)

    monkeypatch.setattr(svc.sandbox, "run", delayed)
    with ThreadPoolExecutor(max_workers=1) as pool:
        job = pool.submit(svc.protect_stage, tenant, doc_id)
        try:
            assert entered.wait(10)
            assert c.post(f"/api/documents/{doc_id}/shred", headers=_headers(c), json={}).status_code == 200
        finally:
            release.set()
        job.result(timeout=20)
    for model in (Document, FindingRow, StoredObject, Version):
        with session(tenant) as s:
            query = s.query(model).filter_by(**({"id": doc_id} if model is Document else {"document_id": doc_id}))
            assert query.count() == 0
    assert c.get(f"/api/documents/{doc_id}").status_code == 404
    assert c.get("/api/security/audit/verify").json()["valid"] is True


def test_delete_during_fingerprinted_export_cannot_leave_an_orphan(app, monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event
    from medshield import services as svc
    from medshield.security.auth import Principal
    from medshield.storage.db import Export, StoredObject, session

    c, _ = _signup(app, "export-race@controls.example")
    doc_id = c.post("/api/documents", headers=_headers(c), files={"file": ("note.txt", b"No identifying values here.")}).json()["id"]
    assert c.post(f"/api/documents/{doc_id}/approve", headers=_headers(c), json={}).status_code == 200
    me = c.get("/api/auth/me").json()["user"]
    p = Principal(me["id"], me["tenant"], me["role"], me["name"], me["email"], 0)
    entered, release = Event(), Event()
    run = svc.sandbox.run

    def delayed(fn, *args):
        if fn is svc.job_protect:
            entered.set()
            assert release.wait(15)
        return run(fn, *args)

    monkeypatch.setattr(svc.sandbox, "run", delayed)
    with ThreadPoolExecutor(max_workers=1) as pool:
        job = pool.submit(svc.create_export, p.tenant_id, p, doc_id, "Research team", "test")
        try:
            assert entered.wait(10)
            assert c.post(f"/api/documents/{doc_id}/shred", headers=_headers(c), json={}).status_code == 200
        finally:
            release.set()
        with pytest.raises(svc.NotFound):
            job.result(timeout=20)
    with session(p.tenant_id) as s:
        assert s.query(Export).filter_by(document_id=doc_id).count() == 0
        assert s.query(StoredObject).filter_by(document_id=doc_id).count() == 0


def test_workspace_migration_is_idempotent_and_keeps_existing_settings(tmp_path):
    from sqlalchemy import create_engine, text
    from medshield.storage.db import _ensure_columns

    eng = create_engine(f"sqlite:///{tmp_path / 'legacy.db'}")
    try:
        with eng.begin() as conn:
            conn.execute(text("CREATE TABLE tenants (id VARCHAR(40) PRIMARY KEY, name VARCHAR(200), dual_control BOOLEAN NOT NULL DEFAULT FALSE)"))
            conn.execute(text("INSERT INTO tenants (id, name) VALUES ('existing', 'Existing Clinic')"))
        _ensure_columns(eng)
        _ensure_columns(eng)
        with eng.connect() as conn:
            row = conn.execute(text("SELECT name, dual_control, stepup_required, samples_loading, samples_error, samples_job FROM tenants")).one()
            assert row == ("Existing Clinic", False, True, False, False, None)
    finally:
        eng.dispose()
