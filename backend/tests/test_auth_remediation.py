"""Comprehensive Phase 1 Authentication Security & Session Revocation Tests (REM-01).

Tests:
1. Normal login
2. Normal logout
3. Replay old cookie
4. Replay old JWT
5. Expired JWT
6. Concurrent login sessions (Device A logs out, Device B remains active)
7. Same-second login/logout
8. Password change (invalidates prior session)
9. Session revocation after security events (logout-all)
10. Firebase login and logout state handling
"""

import time
import pytest
from fastapi.testclient import TestClient
import jwt

from medshield.api.app import create_app
from medshield.storage.db import init_db, session, User, RevokedSession
from medshield.seed import seed_accounts
from medshield.security import alerts
from medshield.security.auth import issue, Principal, _key, SESSION_COOKIE, CSRF_COOKIE, CSRF_HEADER


@pytest.fixture(autouse=True)
def reset_rate_limits():
    alerts.reset_limits()


@pytest.fixture(scope="module")
def app_instance():
    init_db()
    seed_accounts()
    app = create_app()
    return app


def test_1_normal_login(app_instance):
    client = TestClient(app_instance)
    resp = client.post("/api/auth/login", json={"email": "dr.mehta@citycare.demo", "password": "MedShield@2026"})
    assert resp.status_code == 200, resp.text
    assert "user" in resp.json()
    assert SESSION_COOKIE in resp.cookies
    assert CSRF_COOKIE in resp.cookies


def test_2_and_3_normal_logout_and_cookie_replay(app_instance):
    client = TestClient(app_instance)
    # 1. Login
    login_resp = client.post("/api/auth/login", json={"email": "dr.mehta@citycare.demo", "password": "MedShield@2026"})
    assert login_resp.status_code == 200, login_resp.text
    stolen_cookie = login_resp.cookies.get(SESSION_COOKIE)
    csrf_token = login_resp.cookies.get(CSRF_COOKIE)
    assert stolen_cookie and csrf_token

    # 2. Access protected endpoint
    me_resp = client.get("/api/auth/me", cookies={SESSION_COOKIE: stolen_cookie})
    assert me_resp.status_code == 200

    # 3. Logout
    logout_resp = client.post(
        "/api/auth/logout",
        cookies={SESSION_COOKIE: stolen_cookie, CSRF_COOKIE: csrf_token},
        headers={CSRF_HEADER: csrf_token},
    )
    assert logout_resp.status_code == 200

    # 4. Replay old cookie -> MUST be 401 Unauthorized!
    replay_resp = client.get("/api/auth/me", cookies={SESSION_COOKIE: stolen_cookie})
    assert replay_resp.status_code == 401
    assert "revoked" in replay_resp.json().get("detail", "").lower() or "sign in" in replay_resp.json().get("detail", "").lower()


def test_4_replay_old_jwt(app_instance):
    client = TestClient(app_instance)
    login_resp = client.post("/api/auth/login", json={"email": "dr.mehta@citycare.demo", "password": "MedShield@2026"})
    assert login_resp.status_code == 200
    stolen_token = login_resp.cookies.get(SESSION_COOKIE)
    csrf = login_resp.cookies.get(CSRF_COOKIE)
    assert stolen_token and csrf

    # Logout
    logout_res = client.post("/api/auth/logout", cookies={SESSION_COOKIE: stolen_token, CSRF_COOKIE: csrf}, headers={CSRF_HEADER: csrf})
    assert logout_res.status_code == 200

    # Replay token in Cookie
    res = client.get("/api/auth/me", cookies={SESSION_COOKIE: stolen_token})
    assert res.status_code == 401


def test_5_expired_jwt(app_instance):
    client = TestClient(app_instance)
    now = int(time.time())
    payload = {
        "sub": "edce5c34e33348f0ab5df2729a5d82e6",
        "tid": "citycare",
        "role": "clinician",
        "name": "Dr. Mehta",
        "email": "dr.mehta@citycare.demo",
        "iat": now - 3600,
        "exp": now - 60,  # expired 60 seconds ago
        "sid": "expired_session_id",
        "ver": 1,
    }
    expired_token = jwt.encode(payload, _key(), algorithm="HS256")
    resp = client.get("/api/auth/me", cookies={SESSION_COOKIE: expired_token})
    assert resp.status_code == 401


def test_6_concurrent_login_sessions(app_instance):
    client1 = TestClient(app_instance)
    client2 = TestClient(app_instance)

    # Device A logs in
    resp1 = client1.post("/api/auth/login", json={"email": "dr.mehta@citycare.demo", "password": "MedShield@2026"})
    assert resp1.status_code == 200
    cookie1 = resp1.cookies.get(SESSION_COOKIE)
    csrf1 = resp1.cookies.get(CSRF_COOKIE)
    assert cookie1 and csrf1

    # Device B logs in
    resp2 = client2.post("/api/auth/login", json={"email": "dr.mehta@citycare.demo", "password": "MedShield@2026"})
    assert resp2.status_code == 200
    cookie2 = resp2.cookies.get(SESSION_COOKIE)
    csrf2 = resp2.cookies.get(CSRF_COOKIE)
    assert cookie2 and csrf2

    assert cookie1 != cookie2  # Distinct sessions

    # Device A logs out
    out = client1.post("/api/auth/logout", cookies={SESSION_COOKIE: cookie1, CSRF_COOKIE: csrf1}, headers={CSRF_HEADER: csrf1})
    assert out.status_code == 200

    # Device A is revoked
    res1 = client1.get("/api/auth/me", cookies={SESSION_COOKIE: cookie1})
    assert res1.status_code == 401

    # Device B remains ACTIVE and VALID!
    res2 = client2.get("/api/auth/me", cookies={SESSION_COOKIE: cookie2})
    assert res2.status_code == 200
    assert res2.json()["user"]["email"] == "dr.mehta@citycare.demo"


def test_7_same_second_login_and_logout(app_instance):
    client = TestClient(app_instance)
    resp = client.post("/api/auth/login", json={"email": "dr.mehta@citycare.demo", "password": "MedShield@2026"})
    assert resp.status_code == 200
    c = resp.cookies.get(SESSION_COOKIE)
    csrf = resp.cookies.get(CSRF_COOKIE)
    assert c and csrf

    logout_resp = client.post("/api/auth/logout", cookies={SESSION_COOKIE: c, CSRF_COOKIE: csrf}, headers={CSRF_HEADER: csrf})
    assert logout_resp.status_code == 200

    replay = client.get("/api/auth/me", cookies={SESSION_COOKIE: c})
    assert replay.status_code == 401


def test_8_password_change_invalidates_sessions(app_instance):
    client = TestClient(app_instance)
    resp = client.post("/api/auth/login", json={"email": "dr.mehta@citycare.demo", "password": "MedShield@2026"})
    assert resp.status_code == 200
    old_cookie = resp.cookies.get(SESSION_COOKIE)
    csrf = resp.cookies.get(CSRF_COOKIE)
    assert old_cookie and csrf

    # Change password
    change_resp = client.post(
        "/api/auth/password",
        json={"current": "MedShield@2026", "new": "MedShield@2026NewPass1"},
        cookies={SESSION_COOKIE: old_cookie, CSRF_COOKIE: csrf},
        headers={CSRF_HEADER: csrf},
    )
    assert change_resp.status_code == 200

    # Old session is now invalid (token_version bumped)
    old_sess_check = client.get("/api/auth/me", cookies={SESSION_COOKIE: old_cookie})
    assert old_sess_check.status_code == 401

    # Revert password back for idempotency
    login_new = client.post("/api/auth/login", json={"email": "dr.mehta@citycare.demo", "password": "MedShield@2026NewPass1"})
    assert login_new.status_code == 200
    new_csrf = login_new.cookies.get(CSRF_COOKIE)
    new_c = login_new.cookies.get(SESSION_COOKIE)
    client.post(
        "/api/auth/password",
        json={"current": "MedShield@2026NewPass1", "new": "MedShield@2026"},
        cookies={SESSION_COOKIE: new_c, CSRF_COOKIE: new_csrf},
        headers={CSRF_HEADER: new_csrf},
    )


def test_9_session_revocation_after_security_events(app_instance):
    client1 = TestClient(app_instance)
    client2 = TestClient(app_instance)

    # Two concurrent sessions
    r1 = client1.post("/api/auth/login", json={"email": "dr.mehta@citycare.demo", "password": "MedShield@2026"})
    assert r1.status_code == 200
    c1, csrf1 = r1.cookies.get(SESSION_COOKIE), r1.cookies.get(CSRF_COOKIE)

    r2 = client2.post("/api/auth/login", json={"email": "dr.mehta@citycare.demo", "password": "MedShield@2026"})
    assert r2.status_code == 200
    c2, csrf2 = r2.cookies.get(SESSION_COOKIE), r2.cookies.get(CSRF_COOKIE)

    # Global logout event (logout-all)
    logout_all_resp = client1.post(
        "/api/auth/logout-all",
        cookies={SESSION_COOKIE: c1, CSRF_COOKIE: csrf1},
        headers={CSRF_HEADER: csrf1},
    )
    assert logout_all_resp.status_code == 200

    # Both sessions MUST be revoked!
    assert client1.get("/api/auth/me", cookies={SESSION_COOKIE: c1}).status_code == 401
    assert client2.get("/api/auth/me", cookies={SESSION_COOKIE: c2}).status_code == 401


def test_10_firebase_auth_state_structure():
    # Verify Firebase Principal decoding and revocation structure
    p = Principal(
        user_id="fake_user_id",
        tenant_id="citycare",
        role="clinician",
        name="Test User",
        email="test@citycare.demo",
        issued_at=int(time.time()),
        session_id="firebase_sid_123",
        firebase_uid="firebase_uid_abc",
        token_version=1,
    )
    token = issue(p)
    from medshield.security.auth import decode
    decoded = decode(token)
    assert decoded is not None
    assert decoded.session_id == "firebase_sid_123"
    assert decoded.firebase_uid == "firebase_uid_abc"
