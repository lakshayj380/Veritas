"""Request authentication, CSRF enforcement and error mapping."""

from __future__ import annotations

import hashlib
import logging
import time
from contextlib import contextmanager

from fastapi import Depends, HTTPException, Request
from sqlalchemy import exists, select

from ..security.auth import CSRF_COOKIE, CSRF_HEADER, SESSION_COOKIE, FIREBASE_COOKIE, Principal, decode
from ..security.rbac import Perm, allowed
from ..storage.db import User, Tenant, FirebaseIdentity, RevokedSession, session

UNSAFE = {"POST", "PUT", "PATCH", "DELETE"}
log = logging.getLogger("medshield.api.auth_timing")


@contextmanager
def authenticated_session(request: Request, *, include_tenant_name: bool = False):
    """Authenticate and keep the tenant-scoped transaction available to a handler."""
    started = time.perf_counter()
    token = request.cookies.get(SESSION_COOKIE)
    p = decode(token) if token else None
    if p is None:
        raise HTTPException(401, "Sign in required")
    if p.firebase_uid:
        from ..security import firebase
        try:
            claims = firebase.verify_cookie(request.cookies.get(FIREBASE_COOKIE, ""))
        except Exception:
            raise HTTPException(401, "Session expired or unavailable. Sign in again.") from None
        if claims.get("uid") != p.firebase_uid:
            raise HTTPException(401, "Sign in required")
    firebase_done = time.perf_counter()
    # Validate session revocation, user state and identity in one tenant-scoped
    # transaction. The database remains the source of truth on every request.
    with session(p.tenant_id) as s:
        revoked = exists().where(RevokedSession.id == hashlib.sha256(p.session_id.encode()).hexdigest())
        identity = exists().where(FirebaseIdentity.user_id == User.id)
        matching_identity = exists().where(FirebaseIdentity.user_id == User.id,
                                           FirebaseIdentity.uid == firebase.identity_key(p.firebase_uid)) if p.firebase_uid else identity
        q = select(User, revoked, identity, matching_identity).where(User.id == p.user_id)
        if include_tenant_name:
            q = q.add_columns(Tenant.name).outerjoin(Tenant, Tenant.id == User.tenant_id)
        row = s.execute(q).first()
        if row is None:
            raise HTTPException(401, "Your access has been removed. Contact your administrator.")
        u, is_revoked, has_identity, identity_matches = row[:4]
        if is_revoked:
            raise HTTPException(401, "Session has been revoked. Sign in again.")
        if u is None or not u.active or u.tenant_id != p.tenant_id:
            raise HTTPException(401, "Your access has been removed. Contact your administrator.")
        if getattr(p, "token_version", 1) != (getattr(u, "token_version", 1) or 1):
            raise HTTPException(401, "Session expired or revoked. Sign in again.")
        if p.firebase_uid:
            if not identity_matches:
                raise HTTPException(401, "Sign in required")
        elif has_identity and not u.local_auth_enabled:
            raise HTTPException(401, "Sign in with Firebase")
        p.role = u.role
        if include_tenant_name:
            s.info["authenticated_tenant_name"] = row[4] or ""
        identity_done = time.perf_counter()
        log.info("authentication timing firebase_ms=%.0f database_ms=%.0f",
                 (firebase_done - started) * 1000, (identity_done - firebase_done) * 1000)
        if request.method in UNSAFE:
            sent = request.headers.get(CSRF_HEADER, "")
            if not sent or sent != request.cookies.get(CSRF_COOKIE):
                raise HTTPException(403, "CSRF token missing or invalid")
        yield p, s


def principal(request: Request) -> Principal:
    with authenticated_session(request) as (p, _):
        return p


def need(perm: Perm):
    def dep(p: Principal = Depends(principal)) -> Principal:
        if not allowed(p.role, perm):
            raise HTTPException(403, f"Your role cannot {perm.value.replace('_', ' ')}")
        return p

    return dep
