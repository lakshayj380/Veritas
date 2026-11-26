from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, BackgroundTasks, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, select

from ... import services as svc
from ...security.auth import Principal
from ...security.rbac import Perm
from ...storage.db import Document, FindingRow, session
from ..deps import need
from .documents import _err, _label, _names

router = APIRouter(prefix="/api/reviews", tags=["review"])


def _queue_scope(p: Principal):
    conditions = [Document.tenant_id == p.tenant_id,
                  Document.state.in_(["REVIEW_PENDING", "HITL_PENDING"])]
    if p.role == "reviewer":
        conditions.append(Document.reviewer_id == p.user_id)
    return conditions


def _queue(p: Principal, limit: int | None = None, offset: int = 0):
    with session(p.tenant_id) as s:
        pending = (select(FindingRow.document_id, func.count(FindingRow.id).label("count"))
                   .where(FindingRow.tenant_id == p.tenant_id, FindingRow.review == "pending")
                   .group_by(FindingRow.document_id).subquery())
        q = (select(Document, pending.c.count).outerjoin(pending, pending.c.document_id == Document.id)
             .where(*_queue_scope(p)).order_by(Document.updated_at, Document.id))
        if limit is not None:
            q = q.limit(limit).offset(offset)
        names = _names(s)
        out = []
        for d, count in s.execute(q):
            out.append({"id": d.id, "name": _label(p, d), "kind": d.kind, "state": d.state, "reason": d.state_reason,
                        "pending": count or 0, "policy": d.policy, "owner": names.get(d.owner_id, "-"),
                        "reviewer": names.get(d.reviewer_id or "", "-"), "updated_at": d.updated_at.isoformat()})
        return out


class Decision(BaseModel):
    finding_id: str
    decision: Literal["confirm", "reject"]


class Addition(BaseModel):
    entity_type: str
    segment: str = "body"
    start: int = -1
    end: int = -1
    bbox: list[list[float]] | None = None


class DecisionsIn(BaseModel):
    decisions: list[Decision] = Field(default_factory=list, max_length=2000)
    additions: list[Addition] = Field(default_factory=list, max_length=200)
    note: str = Field("", max_length=300)
    complete: bool = True


class ResolveIn(BaseModel):
    action: Literal["redact", "dismiss"]
    justification: str = Field("", max_length=500)


@router.get("")
def review_queue(p: Principal = Depends(need(Perm.REVIEW))):
    return _queue(p)


@router.get("/count")
def review_count(p: Principal = Depends(need(Perm.REVIEW))):
    with session(p.tenant_id) as s:
        return {"count": s.scalar(select(func.count()).select_from(Document).where(*_queue_scope(p)))}


@router.get("/page")
def review_page(limit: int = Query(50, ge=1, le=100), offset: int = Query(0, ge=0),
                p: Principal = Depends(need(Perm.REVIEW))):
    items = _queue(p, limit + 1, offset)
    return {"items": items[:limit], "has_more": len(items) > limit}

@router.post("/{doc_id}/decisions")
def decide(doc_id: str, body: DecisionsIn, background: BackgroundTasks, p: Principal = Depends(need(Perm.REVIEW))):
    with session(p.tenant_id, write_lock=True) as s:
        try:
            d = svc.get_doc(s, p, doc_id)
            changed = svc.review_decisions(s, p, d, [x.model_dump() for x in body.decisions],
                                           [x.model_dump() for x in body.additions], body.note)
        except Exception as exc:
            raise _err(exc) from exc
        pending = svc.pending_count(s, doc_id)
        state = d.state
    rerun = body.complete and pending == 0 and (state == "REVIEW_PENDING" or body.additions or state == "AWAITING_APPROVAL" and changed)
    if rerun:
        background.add_task(svc.protect_stage, p.tenant_id, doc_id, p.user_id)
    return {"changed": changed, "pending": pending, "reprocessing": bool(rerun)}

@router.post("/{doc_id}/resolve")
def resolve(doc_id: str, body: ResolveIn, p: Principal = Depends(need(Perm.REVIEW))):
    try:
        svc.resolve_verification(p.tenant_id, p, doc_id, body.action, body.justification)
    except Exception as exc:
        raise _err(exc) from exc
    with session(p.tenant_id) as s:
        d = s.get(Document, doc_id)
        return {"state": d.state, "version": d.current_version}
