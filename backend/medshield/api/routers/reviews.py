from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, select

from ... import services as svc
from ...security.auth import Principal
from ...security.rbac import Perm
from ...storage.db import Document, FindingRow, Version, session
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


class ConfirmAllCheckedIn(BaseModel):
    expected_version: int = Field(ge=0)
    expected_finding_ids: list[str] = Field(min_length=1, max_length=2000)
    note: str = Field("", max_length=300)


class RedactFlagsCheckedIn(BaseModel):
    expected_version: int = Field(ge=1)
    expected_sha256: str = Field(min_length=64, max_length=64, pattern=r"^[0-9a-f]{64}$")


class RetryCheckedIn(BaseModel):
    expected_state: Literal["QUARANTINED", "VERIFICATION_INCOMPLETE"]
    expected_version: int = Field(ge=0)
    expected_updated_at: str = Field(min_length=1, max_length=40)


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


@router.get("/confirm-all-manifest")
def confirm_all_manifest(p: Principal = Depends(need(Perm.REVIEW))):
    """Snapshot pending finding IDs without exposing original text."""
    with session(p.tenant_id) as s:
        if svc.stepup_required(s, p.tenant_id) and not p.stepped_up:
            raise HTTPException(403, "step-up authentication required")
        total = s.scalar(select(func.count()).select_from(Document).where(*_queue_scope(p))) or 0
        q = (select(Document, FindingRow.id)
             .join(FindingRow, (FindingRow.document_id == Document.id) & (FindingRow.tenant_id == p.tenant_id))
             .where(*_queue_scope(p), Document.state == "REVIEW_PENDING", FindingRow.review == "pending")
             .order_by(Document.updated_at, Document.id, FindingRow.id))
        groups: dict[str, dict] = {}
        for doc, finding_id in s.execute(q):
            if doc.id not in groups:
                try:
                    svc.require_sensitive_content(s, p, doc)
                except Exception as exc:
                    raise _err(exc) from exc
                groups[doc.id] = {"id": doc.id, "name": _label(p, doc), "version": doc.current_version, "finding_ids": []}
            groups[doc.id]["finding_ids"].append(finding_id)
        eligible = [entry for entry in groups.values() if len(entry["finding_ids"]) <= 2000]
        flag_query = (select(Document, Version).join(Version, (Version.document_id == Document.id)
                      & (Version.tenant_id == Document.tenant_id) & (Version.number == Document.current_version))
                      .where(*_queue_scope(p), Document.state == "HITL_PENDING", Document.current_version > 0)
                      .order_by(Document.updated_at, Document.id))
        flagged = []
        for doc, ver in s.execute(flag_query):
            try:
                svc.require_sensitive_content(s, p, doc)
            except Exception as exc:
                raise _err(exc) from exc
            issue_count = len((ver.report or {}).get("issues", []))
            if issue_count:
                flagged.append({"id": doc.id, "name": _label(p, doc), "version": ver.number,
                                "sha256": ver.sha256, "issue_count": issue_count})
        retry_conditions = [Document.tenant_id == p.tenant_id, Document.state.in_(["QUARANTINED", "VERIFICATION_INCOMPLETE"])]
        if p.role == "reviewer":
            retry_conditions.append(Document.reviewer_id == p.user_id)
        retry_docs = s.execute(select(Document).where(*retry_conditions).order_by(Document.updated_at, Document.id)).scalars()
        retries = []
        for doc in retry_docs:
            try:
                svc.require_sensitive_content(s, p, doc)
            except Exception as exc:
                raise _err(exc) from exc
            retries.append({"id": doc.id, "name": _label(p, doc), "version": doc.current_version,
                            "state": doc.state, "updated_at": doc.updated_at.isoformat()})
        return {"items": eligible, "flagged": flagged, "retries": retries,
                "excluded": total - len(eligible) - len(flagged)}


@router.post("/{doc_id}/confirm-all-checked")
def confirm_all_checked(doc_id: str, body: ConfirmAllCheckedIn, background: BackgroundTasks,
                        p: Principal = Depends(need(Perm.REVIEW))):
    with session(p.tenant_id, write_lock=True) as s:
        try:
            d = svc.get_doc(s, p, doc_id)
            svc.require_sensitive_content(s, p, d)
            if d.state != "REVIEW_PENDING" or d.current_version != body.expected_version:
                raise svc.Conflict("Document changed since the batch was selected; review it individually.")
            pending = set(s.execute(select(FindingRow.id).where(
                FindingRow.tenant_id == p.tenant_id, FindingRow.document_id == doc_id,
                FindingRow.review == "pending")).scalars())
            expected = set(body.expected_finding_ids)
            if len(expected) != len(body.expected_finding_ids) or pending != expected:
                raise svc.Conflict("Pending findings changed since the batch was selected; review this document individually.")
            changed = svc.review_decisions(s, p, d, [{"finding_id": fid, "decision": "confirm"} for fid in body.expected_finding_ids], [], body.note)
            svc._set_state(s, d, "PROTECTING", "Bulk review submitted; protection is being re-run")
        except Exception as exc:
            raise _err(exc) from exc
    background.add_task(svc.protect_stage, p.tenant_id, doc_id, p.user_id)
    return {"changed": changed, "pending": 0, "reprocessing": True}


@router.post("/{doc_id}/redact-flags-checked")
def redact_flags_checked(doc_id: str, body: RedactFlagsCheckedIn, p: Principal = Depends(need(Perm.REVIEW))):
    try:
        svc.resolve_verification(p.tenant_id, p, doc_id, "redact", "", expected_version=body.expected_version,
                                 expected_sha256=body.expected_sha256)
    except Exception as exc:
        raise _err(exc) from exc
    with session(p.tenant_id) as s:
        d = svc.get_doc(s, p, doc_id)
        return {"state": d.state, "version": d.current_version}


@router.post("/{doc_id}/retry-checked", status_code=202)
def retry_checked(doc_id: str, body: RetryCheckedIn, background: BackgroundTasks, p: Principal = Depends(need(Perm.REVIEW))):
    with session(p.tenant_id, write_lock=True) as s:
        try:
            d = svc.get_doc(s, p, doc_id)
            svc.require_sensitive_content(s, p, d)
            if d.state != body.expected_state or d.current_version != body.expected_version or d.updated_at.isoformat() != body.expected_updated_at:
                raise svc.Conflict("Document changed since the batch was selected; review it individually.")
            has_analysis = bool(d.summary)
            protect_only = has_analysis and d.state == "VERIFICATION_INCOMPLETE"
            svc.audit.record(s, p.tenant_id, p.user_id, p.role, "document.reprocess", d.id)
            svc._set_state(s, d, "PROTECTING" if protect_only else "PROCESSING", "Bulk retry started")
        except Exception as exc:
            raise _err(exc) from exc
    background.add_task(svc.protect_stage if protect_only else svc.process, p.tenant_id, doc_id)
    return {"id": doc_id, "reprocessing": True}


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
    rerun = body.complete and pending == 0 and (state in ("REVIEW_PENDING", "HITL_PENDING") or body.additions or (state == "AWAITING_APPROVAL" and changed))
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
