"""Contract tests use a fake Admin boundary, never a fake production verifier."""
import time
import pytest

pytest.importorskip("firebase_admin")

from fastapi.testclient import TestClient
from medshield.api.app import create_app
from medshield.security import firebase, alerts


def test_firebase_session_mapping_and_logout(monkeypatch):
    state = {"revoked": False}
    monkeypatch.setattr(firebase, "verify_id", lambda _: {"uid": "synthetic-uid", "email": "firebase-test@example.test", "auth_time": time.time()})
    monkeypatch.setattr(firebase, "create_cookie", lambda _: "test-session")
    def verify(cookie):
        if cookie != "test-session" or state["revoked"]:
            raise ValueError("invalid session")
        return {"uid": "synthetic-uid"}
    monkeypatch.setattr(firebase, "verify_cookie", verify)
    monkeypatch.setattr(firebase, "revoke", lambda _: state.update(revoked=True))
    alerts.reset_limits()
    with TestClient(create_app()) as c:
        body = {"id_token": "synthetic", "organisation": "Test clinic", "name": "Test Person"}
        assert c.post("/api/auth/firebase/session", json=body).status_code == 403
        r = c.post("/api/auth/firebase/session", json=body, headers={"origin": "http://testserver"})
        assert r.status_code == 200, r.text
        assert r.json()["user"]["role"] == "privacy_officer"
        assert c.get("/api/auth/me").status_code == 200
        assert c.post("/api/auth/logout").status_code == 403
        saved = dict(c.cookies)
        assert c.post("/api/auth/logout", headers={"x-csrf-token": r.json()["csrf"]}).status_code == 200
        for key, value in saved.items():
            c.cookies.set(key, value)
        assert c.get("/api/auth/me").status_code == 401


def test_invalid_firebase_token_never_authenticates(monkeypatch):
    def reject(_):
        raise ValueError("bad token")
    monkeypatch.setattr(firebase, "verify_id", reject)
    alerts.reset_limits()
    with TestClient(create_app()) as c:
        r = c.post("/api/auth/firebase/session", json={"id_token": "bad"}, headers={"origin": "http://testserver"})
        assert r.status_code == 401
        assert c.get("/api/auth/me").status_code == 401
        assert c.get("/api/this-endpoint-does-not-exist").status_code == 404


def test_old_signin_and_existing_email_are_not_linked(monkeypatch):
    monkeypatch.setattr(firebase, "create_cookie", lambda _: "test-session")
    alerts.reset_limits()
    with TestClient(create_app()) as c:
        headers = {"origin": "http://testserver"}
        monkeypatch.setattr(firebase, "verify_id", lambda _: {"uid": "another-uid", "email": "firebase-test@example.test", "auth_time": time.time() - 600})
        body = {"id_token": "synthetic", "organisation": "Other clinic", "name": "Other Person"}
        assert c.post("/api/auth/firebase/session", json=body, headers=headers).status_code == 401
        # Test uses a freshly created local account, and must not silently link it by email.
        from medshield.security.auth import hash_password
        from medshield.storage.db import Tenant, User, session
        with session() as s:
            s.add(Tenant(id="firebase-conflict-test", name="Existing"))
            s.flush()
            s.add(User(tenant_id="firebase-conflict-test", email="existing-firebase@example.test", name="Existing", role="clinician", password_hash=hash_password("TestPassword123")))
        monkeypatch.setattr(firebase, "verify_id", lambda _: {"uid": "unlinked-uid", "email": "existing-firebase@example.test", "auth_time": time.time()})
        assert c.post("/api/auth/firebase/session", json=body, headers=headers).status_code == 409
