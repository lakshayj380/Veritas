"""Workspace settings and optional synthetic sample data."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func, select

from ... import services as svc
from ...security import audit
from ...security.auth import Principal
from ...security.rbac import Perm
from ...storage.db import Document, Tenant, User, session
from ...seed import sample_users, start_workspace_samples
from ..deps import need, principal

router = APIRouter(prefix="/api/workspace", tags=["workspace"])


def _info(tenant: str) -> dict:
    with session(tenant) as s:
        members_query = select(func.count()).select_from(User).where(
            User.tenant_id == tenant, User.active, ~User.email.like("%@medshield.invalid")).scalar_subquery()
        docs_query = select(func.count()).select_from(Document).where(Document.tenant_id == tenant).scalar_subquery()
        sample_ids = select(User.id).where(User.tenant_id == tenant,
                                           User.email.like("samples+%@medshield.invalid"), ~User.active)
        samples_query = select(func.count()).select_from(Document).where(
            Document.tenant_id == tenant, Document.owner_id.in_(sample_ids)).scalar_subquery()
        row = s.execute(select(Tenant, members_query, docs_query, samples_query).where(Tenant.id == tenant)).first()
        if row is None:
            raise HTTPException(404, "Workspace not found")
        t, members, docs, samples = row
        return {"id": tenant, "name": t.name if t else tenant, "dual_control": bool(t.dual_control) if t else True,
                "stepup_required": bool(t.stepup_required) if t else True, "members": members, "documents": docs,
                "sample_documents": samples, "samples_loading": bool(t.samples_loading),
                "samples_error": bool(t.samples_error)}


@router.get("")
def get_workspace(p: Principal = Depends(principal)):
    return _info(p.tenant_id)


class WorkspaceIn(BaseModel):
    name: str | None = Field(None, min_length=2, max_length=120)
    dual_control: bool | None = None
    stepup_required: bool | None = None

    @field_validator("name", mode="before")
    @classmethod
    def clean_name(cls, value):
        return " ".join(value.split()) if isinstance(value, str) else value


@router.post("")
def update_workspace(body: WorkspaceIn, p: Principal = Depends(need(Perm.MANAGE_USERS))):
    with session(p.tenant_id, write_lock=True) as s:
        t = s.get(Tenant, p.tenant_id)
        changes = {}
        if body.name is not None and body.name.strip() != t.name:
            t.name = " ".join(body.name.split())
            changes["name"] = t.name
        if body.dual_control is not None and body.dual_control != t.dual_control:
            t.dual_control = body.dual_control
            changes["dual_control"] = body.dual_control
        if body.stepup_required is not None and body.stepup_required != t.stepup_required:
            t.stepup_required = body.stepup_required
            changes["stepup_required"] = body.stepup_required
        if changes:
            audit.record(s, p.tenant_id, p.user_id, p.role, "workspace.settings", p.tenant_id, **changes)
    return _info(p.tenant_id)


@router.post("/samples", status_code=202)
def load_samples(p: Principal = Depends(need(Perm.MANAGE_USERS))):
    """Opt-in: add the synthetic sample records (clearly labelled) to explore the product."""
    try:
        start_workspace_samples(p)
    except svc.Conflict as exc:
        raise HTTPException(409, str(exc)) from exc
    return {"loading": True}


@router.post("/samples/remove")
def remove_samples(p: Principal = Depends(need(Perm.MANAGE_USERS))):
    with session(p.tenant_id, write_lock=True) as s:
        t = s.get(Tenant, p.tenant_id)
        t.samples_job, t.samples_loading, t.samples_error = None, False, False
        ids = [u.id for u in sample_users(s, p.tenant_id)]
        docs = s.execute(select(Document.id).where(Document.tenant_id == p.tenant_id, Document.owner_id.in_(ids))).scalars().all() if ids else []
        n = svc.delete_documents(s, p.tenant_id, list(docs))
        audit.record(s, p.tenant_id, p.user_id, p.role, "workspace.samples_remove", p.tenant_id, removed=n)
    return {"removed": n}
