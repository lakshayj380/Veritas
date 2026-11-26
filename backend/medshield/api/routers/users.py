"""Team management for a workspace (admins and privacy officers)."""

from __future__ import annotations

import secrets
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select

from ...security import audit
from ...security.auth import Principal, hash_password, password_problem, valid_email
from ...security.rbac import Perm
from ...storage.db import User, FirebaseIdentity, session
from ..deps import need

router = APIRouter(prefix="/api/users", tags=["team"])

RoleName = Literal["clinician", "reviewer", "privacy_officer", "admin", "auditor"]


def _row(u: User, me: str, firebase_enabled: bool = False) -> dict:
    return {"id": u.id, "name": u.name, "email": u.email, "role": u.role, "active": u.active,
            "created_at": u.created_at.isoformat(), "is_you": u.id == me, "firebase_enabled": firebase_enabled}


@router.get("")
def list_users(p: Principal = Depends(need(Perm.MANAGE_USERS))):
    with session(p.tenant_id) as s:
        users = s.execute(select(User).where(User.tenant_id == p.tenant_id).order_by(User.created_at)).scalars().all()
        linked = set(s.execute(select(FirebaseIdentity.user_id)).scalars())
        return [_row(u, p.user_id, u.id in linked) for u in users if not u.email.endswith("@medshield.invalid")]


def _firebase_create(email: str, name: str, password: str) -> str:
    from firebase_admin import auth
    from ...security import firebase
    try:
        return firebase.create_member(email, password, name)
    except auth.EmailAlreadyExistsError:
        raise HTTPException(409, "This email already has a Firebase account. Contact an administrator for a verified account migration.") from None
    except Exception:
        raise HTTPException(503, "Could not create the Firebase account. Check Firebase configuration and permissions.") from None


class NewUser(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    email: str = Field(min_length=5, max_length=200)
    role: RoleName
    password: str | None = Field(None, max_length=200)


@router.post("", status_code=201)
def create_user(body: NewUser, p: Principal = Depends(need(Perm.MANAGE_USERS))):
    email = body.email.strip().lower()
    name = " ".join(body.name.split())
    if not valid_email(email):
        raise HTTPException(422, "Enter a valid email address")
    temporary = None
    password = body.password
    if not password:
        temporary = password = f"Ms-{secrets.token_urlsafe(9)}7"
    problem = password_problem(password, email, name)
    if problem:
        raise HTTPException(422, problem)
    with session(p.tenant_id, write_lock=True) as s:
        if s.execute(select(User.id).where(User.email == email)).first():
            raise HTTPException(409, "An account with this email already exists")
        firebase_uid = _firebase_create(email, name, password) if p.firebase_uid else None
        local_password = secrets.token_urlsafe(48) if firebase_uid else password
        u = User(tenant_id=p.tenant_id, email=email, name=name, role=body.role, password_hash=hash_password(local_password), local_auth_enabled=not bool(firebase_uid))
        s.add(u)
        s.flush()
        if firebase_uid:
            from ...security import firebase
            s.add(FirebaseIdentity(uid=firebase.identity_key(firebase_uid), user_id=u.id))
        audit.record(s, p.tenant_id, p.user_id, p.role, "team.add_member", u.id, role=body.role)
        return {"user": _row(u, p.user_id, bool(firebase_uid)), "temporary_password": temporary}


@router.post("/{user_id}/firebase")
def provision_firebase(user_id: str, p: Principal = Depends(need(Perm.MANAGE_USERS))):
    if not p.firebase_uid:
        raise HTTPException(403, "A Firebase administrator session is required")
    from ...security import firebase
    with session(p.tenant_id, write_lock=True) as s:
        u = s.get(User, user_id)
        if u is None or u.tenant_id != p.tenant_id or u.email.endswith("@medshield.invalid"):
            raise HTTPException(404, "member not found")
        if not u.active:
            raise HTTPException(409, "Restore member access before enabling Firebase")
        if s.execute(select(FirebaseIdentity).where(FirebaseIdentity.user_id == u.id)).first():
            raise HTTPException(409, "Firebase is already enabled for this member")
        password = f"Ms-{secrets.token_urlsafe(18)}7"
        uid = _firebase_create(u.email, u.name, password)
        s.add(FirebaseIdentity(uid=firebase.identity_key(uid), user_id=u.id))
        u.password_hash = hash_password(secrets.token_urlsafe(48))
        u.local_auth_enabled = False
        audit.record(s, p.tenant_id, p.user_id, p.role, "team.enable_firebase", u.id)
        return {"user": _row(u, p.user_id, True), "temporary_password": password}


class UpdateUser(BaseModel):
    role: RoleName | None = None
    active: bool | None = None


@router.post("/{user_id}")
def update_user(user_id: str, body: UpdateUser, p: Principal = Depends(need(Perm.MANAGE_USERS))):
    if user_id == p.user_id:
        raise HTTPException(409, "You cannot change your own role or access; ask another administrator")
    with session(p.tenant_id) as s:
        u = s.get(User, user_id)
        if u is None or u.tenant_id != p.tenant_id or u.email.endswith("@medshield.invalid"):
            raise HTTPException(404, "member not found")
        if body.role is not None and body.role != u.role:
            audit.record(s, p.tenant_id, p.user_id, p.role, "team.change_role", u.id, old=u.role, new=body.role)
            u.role = body.role
        if body.active is not None and body.active != u.active:
            audit.record(s, p.tenant_id, p.user_id, p.role, "team.set_access", u.id, active=body.active)
            u.active = body.active
        return _row(u, p.user_id)
