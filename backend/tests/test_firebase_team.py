"""Team provisioning tests use a mocked Firebase Admin boundary."""
import time
import pytest

pytest.importorskip("firebase_admin")

from fastapi.testclient import TestClient
from medshield.api.app import create_app
from medshield.security import alerts, firebase
from medshield.security.auth import hash_password, issue, Principal
from medshield.storage.db import User, session


def test_firebase_team_creation_and_existing_member_migration(monkeypatch):
    calls = []
    monkeypatch.setattr(firebase, "verify_id", lambda _: {"uid": "team-owner-uid", "email": "team-owner@example.test", "auth_time": time.time()})
    monkeypatch.setattr(firebase, "create_cookie", lambda _: "test-cookie")
    monkeypatch.setattr(firebase, "verify_cookie", lambda _: {"uid": "team-owner-uid"})
    def create(email, password, name):
        calls.append((email, password, name))
        return f"uid-{len(calls)}"
    monkeypatch.setattr(firebase, "create_member", create)
    alerts.reset_limits()
    with TestClient(create_app()) as c:
        r = c.post("/api/auth/firebase/session", headers={"origin": "http://testserver"}, json={"id_token": "test", "organisation": "Team Test", "name": "Team Owner"})
        assert r.status_code == 200, r.text
        csrf = {"x-csrf-token": r.json()["csrf"]}
        tenant = r.json()["user"]["tenant"]
        created = c.post("/api/users", headers=csrf, json={"name": "New Member", "email": "new-member@example.test", "role": "reviewer"})
        assert created.status_code == 201, created.text
        assert created.json()["user"]["firebase_enabled"] is True
        assert calls[0][0] == "new-member@example.test"
        assert created.json()["temporary_password"] == calls[0][1]

        with session() as s:
            local = User(tenant_id=tenant, email="old-member@example.test", name="Old Member", role="clinician", password_hash=hash_password("Old-password-123"))
            s.add(local)
            s.flush()
            user_id = local.id
            old_token = issue(Principal(local.id, tenant, local.role, local.name, local.email, 0))
        old = TestClient(c.app)
        old.cookies.set("ms_session", old_token)
        assert old.get("/api/auth/me").status_code == 200
        assert c.post(f"/api/users/{user_id}/firebase").status_code == 403
        result = c.post(f"/api/users/{user_id}/firebase", headers=csrf)
        assert result.status_code == 200, result.text
        assert result.json()["temporary_password"] == calls[1][1]
        assert old.get("/api/auth/me").status_code == 401
        assert old.post("/api/auth/login", json={"email": "old-member@example.test", "password": "Old-password-123"}).status_code == 401
        assert c.post(f"/api/users/{user_id}/firebase", headers=csrf).status_code == 409
        assert next(m for m in c.get("/api/users").json() if m["id"] == user_id)["firebase_enabled"]
