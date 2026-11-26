from __future__ import annotations

import hashlib
from zipfile import BadZipFile

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import func, select

from ... import services as svc
from ...security import alerts, audit
from ...security.auth import Principal
from ...security.rbac import Perm, describe
from ...storage.db import Alert, AuditEvent, User, session
from ..deps import need
from .documents import _err

router = APIRouter(prefix="/api/security", tags=["security"])


@router.get("/audit")
def audit_log(limit: int = Query(100, le=500), before: int | None = None, action: str | None = None,
              p: Principal = Depends(need(Perm.VIEW_AUDIT))):
    with session(p.tenant_id) as s:
        q = select(AuditEvent).where(AuditEvent.tenant_id == p.tenant_id)
        if before:
            q = q.where(AuditEvent.id < before)
        if action:
            q = q.where(AuditEvent.action.like(f"{action}%"))
        names = {u.id: u.name for u in s.execute(select(User)).scalars()}
        rows = s.execute(q.order_by(AuditEvent.id.desc()).limit(limit)).scalars().all()
        total = s.execute(select(func.count()).select_from(AuditEvent).where(AuditEvent.tenant_id == p.tenant_id)).scalar()
        return {"total": total, "events": [
            {"seq": e.seq, "ts": e.ts.isoformat(), "actor": names.get(e.actor_id, e.actor_id), "role": e.actor_role,
             "action": e.action, "target": e.target, "outcome": e.outcome, "details": e.details,
             "hash": e.hash, "prev_hash": e.prev_hash} for e in rows]}


@router.get("/audit/verify")
def audit_verify(p: Principal = Depends(need(Perm.VIEW_AUDIT))):
    with session(p.tenant_id) as s:
        res = audit.verify_chain(s, p.tenant_id)
        audit.record(s, p.tenant_id, p.user_id, p.role, "security.audit_verify", "", "success" if res["valid"] else "failure",
                     events=res["events"])
        return res


@router.get("/alerts")
def list_alerts(p: Principal = Depends(need(Perm.VIEW_ALERTS))):
    with session(p.tenant_id) as s:
        names = {u.id: u.name for u in s.execute(select(User)).scalars()}
        rows = s.execute(select(Alert).where(Alert.tenant_id == p.tenant_id).order_by(Alert.ts.desc()).limit(200)).scalars()
        return [{"id": a.id, "ts": a.ts.isoformat(), "severity": a.severity, "rule": a.rule,
                 "actor": names.get(a.actor_id, a.actor_id), "target": a.target, "details": a.details,
                 "acknowledged": bool(a.acknowledged_by), "acknowledged_by": names.get(a.acknowledged_by or "", None)}
                for a in rows]


@router.get("/alerts/count")
def alert_count(p: Principal = Depends(need(Perm.VIEW_ALERTS))):
    # Preserve the badge's existing semantics: count only the latest 200 alerts.
    with session(p.tenant_id) as s:
        recent = (select(Alert.acknowledged_by).where(Alert.tenant_id == p.tenant_id)
                  .order_by(Alert.ts.desc()).limit(200).subquery())
        return {"count": s.scalar(select(func.count()).select_from(recent).where(recent.c.acknowledged_by.is_(None)))}


@router.post("/alerts/{alert_id}/ack")
def ack(alert_id: str, p: Principal = Depends(need(Perm.VIEW_ALERTS))):
    with session(p.tenant_id) as s:
        a = s.get(Alert, alert_id)
        if a is None or a.tenant_id != p.tenant_id:
            raise HTTPException(404, "alert not found")
        a.acknowledged_by = p.user_id
        audit.record(s, p.tenant_id, p.user_id, p.role, "security.alert_ack", alert_id)
        return {"ok": True}


class TraceIn(BaseModel):
    text: str = Field(min_length=3, max_length=500_000)


@router.post("/trace")
def trace(body: TraceIn, p: Principal = Depends(need(Perm.TRACE_LEAK))):
    if not alerts.rate_check(p.user_id, "trace"):
        raise HTTPException(429, "rate limit")
    with session(p.tenant_id) as s:
        return {"candidates": svc.trace_leak(s, p, body.text)}


@router.post("/trace/file")
def trace_file(file: UploadFile = File(...), p: Principal = Depends(need(Perm.TRACE_LEAK))):
    if not alerts.rate_check(p.user_id, "trace"):
        raise HTTPException(429, "rate limit")
    limit = 25 * 1024 * 1024
    data = file.file.read(limit + 1)
    if len(data) > limit:
        raise HTTPException(413, "File exceeds the 25 MB limit")
    if not data:
        raise HTTPException(400, "The uploaded file is empty")
    try:
        if data.startswith(b"%PDF") or data.startswith((b"\x89PNG\r\n\x1a\n", b"\xff\xd8\xff")):
            from ...formats.documents import _image_pages, _pdf_pages
            pages = _pdf_pages(data) if data.startswith(b"%PDF") else _image_pages(data)
            text = "\n".join(page.text for page, _, _ in pages)
        elif data.startswith(b"PK\x03\x04"):
            from ...formats.structured import HANDLERS
            parsed = HANDLERS["xlsx"].parse(data)
            text = "\n".join(segment.text for segment in parsed.segments)
        else:
            text = data.decode("utf-8", "strict")
    except (ValueError, UnicodeError, RuntimeError, BadZipFile) as exc:
        raise HTTPException(415, "Could not read this file. Upload a readable PDF, image, spreadsheet, or text file.") from exc
    with session(p.tenant_id) as s:
        return {"candidates": svc.trace_leak(s, p, text, hashlib.sha256(data).hexdigest())}


class DrillIn(BaseModel):
    probe: str = Field(min_length=3, max_length=80)


@router.post("/breach-drill")
def breach_drill(body: DrillIn, p: Principal = Depends(need(Perm.BREACH_DRILL))):
    with session(p.tenant_id) as s:
        try:
            return svc.breach_drill(s, p, body.probe)
        except Exception as exc:
            raise _err(exc) from exc


@router.get("/roles")
def roles(p: Principal = Depends(need(Perm.LIST_DOCUMENTS))):
    return describe()
