from __future__ import annotations

import logging
import re
import hashlib
import secrets
import time
from datetime import datetime, timedelta, timezone
from urllib.parse import urlsplit

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select, delete

log = logging.getLogger("medshield.api.auth")

from ...config import settings
from ...security import alerts, audit
from ...security.auth import (CSRF_COOKIE, SESSION_COOKIE, FIREBASE_COOKIE, Principal, check_password, hash_password, issue, new_csrf,
                               password_problem, valid_email)
from ...security.rbac import describe
from ...storage.db import Tenant, User, FirebaseIdentity, RevokedSession, session
from ..deps import authenticated_session, principal

router = APIRouter(prefix="/api/auth", tags=["auth"])


class LoginIn(BaseModel):
    email: str = Field(max_length=200)
    password: str = Field(max_length=200)


class StepUpIn(BaseModel):
    password: str = Field(max_length=200)


class SignupIn(BaseModel):
    organisation: str = Field(min_length=2, max_length=120)
    name: str = Field(min_length=2, max_length=120)
    email: str = Field(min_length=5, max_length=200)
    password: str = Field(min_length=1, max_length=200)
    sample_data: bool = False

    @field_validator("organisation", "name", mode="before")
    @classmethod
    def clean_name(cls, value):
        return " ".join(value.split()) if isinstance(value, str) else value


class PasswordIn(BaseModel):
    current: str = Field(max_length=200)
    new: str = Field(max_length=200)


class FirebaseIn(BaseModel):
    id_token: str = Field(min_length=1, max_length=16384)
    organisation: str | None = Field(default=None, min_length=2, max_length=120)
    name: str | None = Field(default=None, min_length=2, max_length=120)


@router.get("/firebase/ready")
def firebase_ready():
    from ...security import firebase
    if not firebase.ready():
        raise HTTPException(503, "Firebase server credentials are not configured")
    return {"ready": True}


@router.post("/firebase/session")
def firebase_session(body: FirebaseIn, request: Request, response: Response):
    from ...security import firebase

    # A cross-origin attacker must not be able to force a victim into their account.
    origin = request.headers.get("origin", "")
    own = f"{request.url.scheme}://{request.headers.get('host', '')}"
    if not origin or origin not in (own, *settings().allowed_origins):
        raise HTTPException(403, "Invalid request origin")
    if not alerts.rate_check(request.client.host if request.client else "?", "login_fail"):
        raise HTTPException(429, "Too many attempts. Try again later.")
    try:
        claims = firebase.verify_id(body.id_token)
        auth_time = claims.get("auth_time", 0)
        if not isinstance(auth_time, (int, float)) or not 0 <= time.time() - auth_time < 300:
            raise ValueError("recent sign-in required")
        uid = claims["uid"]
        email = claims.get("email", "").strip().lower()
        if not uid or not valid_email(email):
            raise ValueError("invalid identity")
        cookie = firebase.create_cookie(body.id_token)
    except Exception:
        raise HTTPException(401, "Firebase authentication failed or is unavailable") from None

    with session(write_lock=True) as s:
        identity = s.get(FirebaseIdentity, firebase.identity_key(uid))
        if identity is None:
            if not settings().allow_signup or not body.organisation or not body.name:
                raise HTTPException(403, "No workspace is linked to this account. Create a workspace first.")
            if s.execute(select(User.id).where(User.email == email)).first():
                raise HTTPException(409, "This email is already associated with an account; contact an administrator.")
            org, name = " ".join(body.organisation.split()), " ".join(body.name.split())
            if len(org) < 2 or len(name) < 2:
                raise HTTPException(422, "Enter an organisation and name")
            tid = _slug(org)
            s.add(Tenant(id=tid, name=org, dual_control=False, stepup_required=False))
            s.flush()
            u = User(tenant_id=tid, email=email, name=name, role="privacy_officer", local_auth_enabled=False,
                     password_hash=hash_password(secrets.token_urlsafe(48)))
            s.add(u)
            s.flush()
            s.add(FirebaseIdentity(uid=firebase.identity_key(uid), user_id=u.id))
        else:
            u = s.get(User, identity.user_id)
            if u is None or not u.active:
                raise HTTPException(401, "Your access has been removed")
        tenant = s.get(Tenant, u.tenant_id)
        sid = secrets.token_hex(16)
        p = Principal(u.id, u.tenant_id, u.role, u.name, u.email, int(time.time()),
                      session_id=sid,
                      firebase_uid=uid,
                      token_version=getattr(u, "token_version", 1) or 1)
    csrf = _set_cookies(response, issue(p))
    response.set_cookie(FIREBASE_COOKIE, cookie, httponly=True, secure=settings().cookie_secure,
                        samesite="strict", max_age=settings().session_minutes * 60, path="/")
    with session(p.tenant_id) as s:
        audit.record(s, p.tenant_id, p.user_id, p.role, "auth.login", p.user_id, "success")
    return {"user": _me(p, tenant.name if tenant else ""), "csrf": csrf}


def _set_cookies(resp: Response, token: str) -> str:
    s = settings()
    csrf = new_csrf()
    resp.set_cookie(SESSION_COOKIE, token, httponly=True, secure=s.cookie_secure, samesite="strict",
                    max_age=s.session_minutes * 60, path="/")
    resp.set_cookie(CSRF_COOKIE, csrf, httponly=False, secure=s.cookie_secure, samesite="strict",
                    max_age=s.session_minutes * 60, path="/")
    return csrf


def _me(p: Principal, tenant_name: str = "") -> dict:
    return {"id": p.user_id, "name": p.name, "email": p.email, "role": p.role, "tenant": p.tenant_id,
            "tenant_name": tenant_name, "stepped_up": p.stepped_up, "stepup_until": p.stepup_until,
            "auth_provider": "firebase" if p.firebase_uid else "local"}


@router.post("/login")
def login(body: LoginIn, request: Request, response: Response):
    email = body.email.strip().lower()
    ip = request.client.host if request.client else "?"
    if not alerts.rate_check(f"{email}|{ip}", "login_fail"):
        raise HTTPException(429, "Too many attempts. Try again in a few minutes.")
    with session() as s:
        u = s.execute(select(User).where(User.email == email)).scalar_one_or_none()
        if u is None:
            raise HTTPException(401, "Email or password is incorrect")
        valid_password = check_password(body.password, u.password_hash)
        if not u.active or not u.local_auth_enabled or not valid_password:
            if u is not None:
                with session(u.tenant_id) as s2:
                    audit.record(s2, u.tenant_id, u.id, u.role, "auth.login", u.id, "failure")
            raise HTTPException(401, "Email or password is incorrect")
        tenant = s.get(Tenant, u.tenant_id)
        sid = secrets.token_hex(16)
        p = Principal(u.id, u.tenant_id, u.role, u.name, u.email, int(time.time()),
                      session_id=sid,
                      token_version=getattr(u, "token_version", 1) or 1)
    token = issue(p)
    csrf = _set_cookies(response, token)
    with session(p.tenant_id) as s:
        audit.record(s, p.tenant_id, p.user_id, p.role, "auth.login", p.user_id, "success")
    return {"user": _me(p, tenant.name if tenant else ""), "csrf": csrf}


@router.post("/logout")
def logout(response: Response, p: Principal = Depends(principal)):
    if p.firebase_uid:
        from ...security import firebase
        try:
            firebase.revoke(p.firebase_uid)
        except Exception:
            raise HTTPException(503, "Could not revoke the session; try again") from None
    with session(p.tenant_id, write_lock=True) as s:
        sid_hash = hashlib.sha256(p.session_id.encode()).hexdigest()
        if s.get(RevokedSession, sid_hash) is None:
            s.add(RevokedSession(id=sid_hash, tenant_id=p.tenant_id,
                                 expires_at=datetime.now(timezone.utc) + timedelta(minutes=settings().session_minutes)))
        audit.record(s, p.tenant_id, p.user_id, p.role, "auth.logout", p.user_id)
    response.delete_cookie(SESSION_COOKIE, path="/")
    response.delete_cookie(CSRF_COOKIE, path="/")
    response.delete_cookie(FIREBASE_COOKIE, path="/")
    return {"ok": True}


@router.post("/logout-all")
def logout_all(response: Response, p: Principal = Depends(principal)):
    if p.firebase_uid:
        from ...security import firebase
        try:
            firebase.revoke(p.firebase_uid)
        except Exception:
            raise HTTPException(503, "Could not revoke the session; try again") from None
    with session(p.tenant_id, write_lock=True) as s:
        u = s.get(User, p.user_id)
        if u is not None:
            u.token_version = (getattr(u, "token_version", 1) or 1) + 1
        if p.session_id:
            sid_hash = hashlib.sha256(p.session_id.encode()).hexdigest()
            if s.get(RevokedSession, sid_hash) is None:
                s.add(RevokedSession(id=sid_hash, tenant_id=p.tenant_id,
                                     expires_at=datetime.now(timezone.utc) + timedelta(minutes=settings().session_minutes)))
        audit.record(s, p.tenant_id, p.user_id, p.role, "auth.logout_all", p.user_id)
    response.delete_cookie(SESSION_COOKIE, path="/")
    response.delete_cookie(CSRF_COOKIE, path="/")
    response.delete_cookie(FIREBASE_COOKIE, path="/")
    return {"ok": True}


@router.get("/me")
def me(request: Request):
    with authenticated_session(request, include_tenant_name=True) as (p, s):
        return {"user": _me(p, s.info["authenticated_tenant_name"]), "permissions": describe().get(p.role, [])}


@router.post("/step-up")
def step_up(body: StepUpIn, response: Response, p: Principal = Depends(principal)):
    if not alerts.rate_check(p.user_id, "password"):
        raise HTTPException(429, "Too many attempts. Try again later.")
    with session() as s:
        u = s.get(User, p.user_id)
        ok = u is not None and check_password(body.password, u.password_hash)
    with session(p.tenant_id) as s:
        audit.record(s, p.tenant_id, p.user_id, p.role, "auth.step_up", p.user_id, "success" if ok else "failure")
    if not ok:
        raise HTTPException(401, "Re-authentication failed")
    token = issue(p, stepup=True)
    csrf = _set_cookies(response, token)
    from ...security.auth import decode

    return {"user": _me(decode(token)), "csrf": csrf}


@router.post("/firebase/step-up")
def firebase_step_up(body: FirebaseIn, response: Response, p: Principal = Depends(principal)):
    from ...security import firebase
    if not p.firebase_uid:
        raise HTTPException(403, "Firebase session required")
    try:
        claims = firebase.verify_id(body.id_token)
        age = time.time() - claims.get("auth_time", 0)
        if claims.get("uid") != p.firebase_uid or not 0 <= age < 300:
            raise ValueError("invalid identity")
    except Exception:
        raise HTTPException(401, "Re-authentication failed") from None
    token = issue(p, stepup=True)
    csrf = _set_cookies(response, token)
    from ...security.auth import decode
    return {"user": _me(decode(token)), "csrf": csrf}


def _slug(org: str) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", org.lower()).strip("-")[:24] or "workspace"
    return f"{base}-{secrets.token_hex(3)}"


@router.get("/config")
def auth_config():
    return {"signup": settings().allow_signup, "demo": settings().seed_demo}


@router.post("/signup", status_code=201)
def signup(body: SignupIn, request: Request, response: Response):
    """Create a new hospital workspace. The creator becomes its privacy officer."""
    if not settings().allow_signup:
        raise HTTPException(403, "Self-service sign-up is disabled on this deployment")
    ip = request.client.host if request.client else "?"
    if not alerts.rate_check(ip, "signup"):
        raise HTTPException(429, "Too many sign-ups from this network. Try again later.")
    email = body.email.strip().lower()
    name = " ".join(body.name.split())
    org = " ".join(body.organisation.split())
    if not valid_email(email):
        raise HTTPException(422, "Enter a valid email address")
    problem = password_problem(body.password, email, name)
    if problem:
        raise HTTPException(422, problem)
    with session() as s:
        if s.execute(select(User.id).where(User.email == email)).first():
            raise HTTPException(409, "An account with this email already exists. Sign in instead.")
        tid = _slug(org)
        # a new workspace starts as a one-person team: no second approver, no password re-prompts.
        # Both can be switched on in Settings as the team grows.
        s.add(Tenant(id=tid, name=org, dual_control=False, stepup_required=False))
        s.flush()
        u = User(tenant_id=tid, email=email, name=name, role="privacy_officer", password_hash=hash_password(body.password),
                 token_version=1)
        s.add(u)
        s.flush()
        p = Principal(u.id, tid, u.role, u.name, u.email, 0, token_version=1)
    with session(tid) as s:
        audit.record(s, tid, p.user_id, p.role, "workspace.create", tid, organisation=org, sample_data=body.sample_data)
        audit.record(s, tid, p.user_id, p.role, "auth.login", p.user_id, "success")
    if body.sample_data:
        from ...seed import start_workspace_samples

        start_workspace_samples(p)
    csrf = _set_cookies(response, issue(p))
    return {"user": _me(p, org), "csrf": csrf}


@router.post("/password")
def change_password(body: PasswordIn, response: Response, p: Principal = Depends(principal)):
    if not alerts.rate_check(p.user_id, "password"):
        raise HTTPException(429, "Too many attempts. Try again later.")
    with session(p.tenant_id, write_lock=True) as s:
        u = s.get(User, p.user_id)
        if u is None or not check_password(body.current, u.password_hash):
            ok = False
        else:
            problem = password_problem(body.new, u.email, u.name)
            if problem:
                raise HTTPException(422, problem)
            if body.new == body.current:
                raise HTTPException(422, "Choose a password different from the current one")
            u.password_hash = hash_password(body.new)
            u.token_version = (getattr(u, "token_version", 1) or 1) + 1
            p.token_version = u.token_version
            ok = True
    with session(p.tenant_id) as s:
        audit.record(s, p.tenant_id, p.user_id, p.role, "auth.password_change", p.user_id, "success" if ok else "failure")
    if not ok:
        raise HTTPException(401, "Current password is incorrect")
    token = issue(p)
    _set_cookies(response, token)
    return {"ok": True}
