from __future__ import annotations

import csv
import io

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func, or_, select
from sqlalchemy.orm import aliased

from ... import services as svc
from ...config import settings
from ...formats.base import UnsupportedFormat
from ...security.auth import Principal
from ...security.rbac import Perm, allowed, can_see_document_content
from ...storage import blobs
from ...storage.db import Approval, AuditEvent, Document, Export, FindingRow, User, Version, session
from ..deps import authenticated_session, need, principal

router = APIRouter(prefix="/api/documents", tags=["documents"])
NO_STORE = {"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"}


def _visible(p: Principal, d: Document) -> bool:
    if p.role == "clinician":
        return d.owner_id == p.user_id
    if p.role == "reviewer":
        return d.reviewer_id == p.user_id
    return True


def _label(p: Principal, d: Document) -> str:
    if can_see_document_content(p.role, p.user_id, d.owner_id, d.reviewer_id) and d.state != "SHREDDED":
        try:
            return svc.open_filename(d)
        except Exception:
            pass
    return f"Document {d.id[:8]}{d.extension}"


def _row(p: Principal, d: Document, names: dict[str, str], pending: int = 0) -> dict:
    return {
        "id": d.id, "name": _label(p, d), "kind": d.kind, "policy": d.policy, "purpose": d.purpose, "state": d.state,
        "state_reason": d.state_reason, "size": d.size, "created_at": d.created_at.isoformat(),
        "updated_at": d.updated_at.isoformat(), "owner": names.get(d.owner_id, "-"),
        "reviewer": names.get(d.reviewer_id or "", "-"), "findings": d.summary.get("total", 0),
        "by_route": d.summary.get("by_route", {}), "pending_review": pending, "current_version": d.current_version,
    }


def _names(s) -> dict[str, str]:
    return {u.id: u.name for u in s.execute(select(User)).scalars()}


def _err(exc: Exception) -> HTTPException:
    if isinstance(exc, svc.NotFound):
        return HTTPException(404, str(exc))
    if isinstance(exc, svc.Gone):
        return HTTPException(410, str(exc))
    if isinstance(exc, svc.Denied):
        return HTTPException(403, str(exc))
    if isinstance(exc, svc.Conflict):
        if getattr(exc, "payload", None):
            return HTTPException(409, {"detail": str(exc), **exc.payload})
        return HTTPException(409, str(exc))
    if isinstance(exc, (UnsupportedFormat, ValueError)):
        return HTTPException(415, str(exc))
    raise exc


@router.post("", status_code=202)
async def upload(background: BackgroundTasks, file: UploadFile = File(...), policy: str = Form("research"),
                 purpose: str = Form("Research cohort"), p: Principal = Depends(need(Perm.UPLOAD))):
    limit = settings().max_upload_mb * 1024 * 1024
    data = await file.read(limit + 1)
    if len(data) > limit:
        raise HTTPException(413, f"File exceeds {settings().max_upload_mb} MB")
    if not data:
        raise HTTPException(422, "Empty file")
    try:
        if settings().trocr_model_dir:
            from ...pipeline import detect_kind
            if detect_kind(file.filename or "upload", data) == "image":
                from ...formats.trocr import TrOCRUnavailable, check_local_availability
                try:
                    check_local_availability(settings().trocr_model_dir)
                except TrOCRUnavailable as exc:
                    raise HTTPException(503, str(exc)) from None
        with session(p.tenant_id, write_lock=True) as s:
            doc = svc.create_document(s, p, file.filename or "upload", data, policy, purpose)
            doc_id = doc.id
    except Exception as exc:
        raise _err(exc) from exc
    background.add_task(svc.process, p.tenant_id, doc_id)
    return {"id": doc_id, "state": "RECEIVED"}


@router.get("")
def list_documents(p: Principal = Depends(need(Perm.LIST_DOCUMENTS))):
    with session(p.tenant_id) as s:
        owner = aliased(User)
        reviewer = aliased(User)
        pending = (select(FindingRow.document_id, func.count().label("total"))
                   .where(FindingRow.tenant_id == p.tenant_id, FindingRow.review == "pending")
                   .group_by(FindingRow.document_id).subquery())
        q = (select(Document, owner.name, reviewer.name, pending.c.total)
             .outerjoin(owner, (owner.id == Document.owner_id) & (owner.tenant_id == p.tenant_id))
             .outerjoin(reviewer, (reviewer.id == Document.reviewer_id) & (reviewer.tenant_id == p.tenant_id))
             .outerjoin(pending, pending.c.document_id == Document.id)
             .where(Document.tenant_id == p.tenant_id).order_by(Document.created_at.desc()))
        if p.role == "clinician":
            q = q.where(Document.owner_id == p.user_id)
        elif p.role == "reviewer":
            q = q.where(Document.reviewer_id == p.user_id)
        return [_row(p, d, {d.owner_id: owner_name or "-", d.reviewer_id or "": reviewer_name or "-"}, count or 0)
                for d, owner_name, reviewer_name, count in s.execute(q)]


@router.get("/overview")
def document_overview(request: Request):
    """Counts and recent rows for the dashboard without loading every filename."""
    with authenticated_session(request) as (p, s):
        if not allowed(p.role, Perm.LIST_DOCUMENTS):
            raise HTTPException(403, f"Your role cannot {Perm.LIST_DOCUMENTS.value.replace('_', ' ')}")
        scope = [Document.tenant_id == p.tenant_id]
        if p.role == "clinician":
            scope.append(Document.owner_id == p.user_id)
        elif p.role == "reviewer":
            scope.append(Document.reviewer_id == p.user_id)
        ranked = (select(Document.state.label("state"), Document.id.label("id"), Document.created_at.label("created_at"),
                         func.count().over(partition_by=Document.state).label("count"),
                         func.row_number().over(partition_by=Document.state,
                             order_by=(Document.created_at.desc(), Document.id.desc())).label("state_rank"),
                         func.row_number().over(order_by=(Document.created_at.desc(), Document.id.desc())).label("recent_rank"))
                  .where(*scope).subquery())
        owner = aliased(User)
        reviewer = aliased(User)
        q = (select(Document, owner.name, reviewer.name, ranked.c.count, ranked.c.state_rank, ranked.c.recent_rank)
             .join(ranked, ranked.c.id == Document.id)
             .outerjoin(owner, (owner.id == Document.owner_id) & (owner.tenant_id == p.tenant_id))
             .outerjoin(reviewer, (reviewer.id == Document.reviewer_id) & (reviewer.tenant_id == p.tenant_id))
             .where(Document.tenant_id == p.tenant_id, or_(ranked.c.state_rank == 1, ranked.c.recent_rank <= 7))
             .order_by(ranked.c.recent_rank))
        states, recent = {}, []
        for d, owner_name, reviewer_name, count, state_rank, recent_rank in s.execute(q):
            if state_rank == 1:
                states[d.state] = {"count": count, "first_id": d.id, "created_at": d.created_at.isoformat()}
            if recent_rank <= 7:
                recent.append(_row(p, d, {d.owner_id: owner_name or "-", d.reviewer_id or "": reviewer_name or "-"}))
        return {"states": states, "recent": recent}


@router.get("/{doc_id}")
def detail(doc_id: str, p: Principal = Depends(principal)):
    with session(p.tenant_id) as s:
        try:
            d = svc.get_doc(s, p, doc_id)
        except Exception as exc:
            raise _err(exc) from exc
        if not _visible(p, d) or not allowed(p.role, Perm.LIST_DOCUMENTS):
            raise HTTPException(404, "document not found")
        names = _names(s)
        versions = s.execute(select(Version).where(Version.document_id == d.id).order_by(Version.number)).scalars().all()
        approvals = s.execute(select(Approval).where(Approval.document_id == d.id)).scalars().all()
        exports = s.execute(select(Export).where(Export.document_id == d.id)).scalars().all()
        events = s.execute(select(AuditEvent).where(AuditEvent.target == d.id).order_by(AuditEvent.id)).scalars().all()
        pending = svc.pending_count(s, d.id)
        content = can_see_document_content(p.role, p.user_id, d.owner_id, d.reviewer_id)
        cur = next((v for v in versions if v.number == d.current_version), None)
        return {
            **_row(p, d, names, pending),
            "summary": d.summary,
            "versions": [{"number": v.number, "role": v.role, "parent": v.parent, "sha256": v.sha256,
                          "outcome": v.outcome, "actions": v.actions, "created_at": v.created_at.isoformat(),
                          "created_by": names.get(v.created_by, v.created_by)} for v in versions],
            "verification": cur.report if cur and cur.report else None,
            "approvals": [{"version": a.version, "sha256": a.sha256, "approver": names.get(a.approver_id, "-"),
                           "note": a.note, "created_at": a.created_at.isoformat()} for a in approvals],
            "exports": [{"id": e.id, "recipient": e.recipient, "purpose": e.purpose, "version": e.version,
                         "fingerprinted": bool(e.fingerprint_tokens), "created_at": e.created_at.isoformat(),
                         "expires_at": e.expires_at.isoformat(), "downloads": e.downloads}
                        for e in exports if e.created_by == p.user_id or p.role == "privacy_officer"],
            "timeline": [{"seq": e.seq, "ts": e.ts.isoformat(), "action": e.action, "actor": names.get(e.actor_id, e.actor_id),
                          "outcome": e.outcome, "details": e.details} for e in events],
            "can": {
                "view_content": content,
                "review": allowed(p.role, Perm.REVIEW) and (p.role != "reviewer" or d.reviewer_id == p.user_id),
                "approve": allowed(p.role, Perm.APPROVE) and (d.owner_id != p.user_id or not svc._dual_control(s, p.tenant_id)),
                "export": allowed(p.role, Perm.EXPORT) and (p.role != "clinician" or d.owner_id == p.user_id),
                "view_original": allowed(p.role, Perm.VIEW_ORIGINAL),
                "shred": allowed(p.role, Perm.SHRED),
            },
            "needs_stepup": svc.stepup_required(s, p.tenant_id),
        }


@router.get("/{doc_id}/findings")
def findings(doc_id: str, p: Principal = Depends(need(Perm.VIEW_FINDINGS))):
    with session(p.tenant_id) as s:
        try:
            d = svc.get_doc(s, p, doc_id)
            svc.require_sensitive_content(s, p, d)
        except Exception as exc:
            raise _err(exc) from exc
        rows = s.execute(select(FindingRow).where(FindingRow.document_id == d.id)).scalars().all()
        segments: dict[str, str] = {}
        from sqlalchemy import select as _sel

        from ...storage.db import StoredObject

        aobj = s.execute(_sel(StoredObject).where(StoredObject.document_id == d.id, StoredObject.area == "analysis")
                         .order_by(StoredObject.created_at.desc())).scalars().first()
        if aobj is not None:
            a = svc.analysis_from_json(blobs.get(s, p.tenant_id, aobj.id))
            segments = {seg.id: seg.text for seg in a.parsed.segments}
            labels = {seg.id: seg.label for seg in a.parsed.segments}
        else:
            labels = {}
        svc.touch(s, p, d, "findings_view")
        out = []
        for r in rows:
            seg = segments.get(r.segment, "")
            text = seg[r.start : r.end] if r.start >= 0 else ""
            out.append({"id": r.id, "key": r.key, "entity_type": r.entity_type, "category": r.category, "score": r.score,
                        "route": r.route, "review": r.review, "segment": r.segment, "label": labels.get(r.segment),
                        "start": r.start, "end": r.end, "bbox": r.bbox, "sources": r.sources, "reasons": r.reasons,
                        "manual": r.manual, "text": text,
                        "context": [seg[max(0, r.start - 40) : r.start], seg[r.end : r.end + 40]] if r.start >= 0 else None})
        return {"findings": out, "pages": (d.summary.get("meta") or {}).get("page_sizes")}


@router.get("/{doc_id}/source")
def source(doc_id: str, p: Principal = Depends(need(Perm.VIEW_FINDINGS))):
    """Original text segments for review (assigned reviewer / owner / privacy officer only)."""
    with session(p.tenant_id) as s:
        try:
            d = svc.get_doc(s, p, doc_id)
            svc.require_sensitive_content(s, p, d)
        except Exception as exc:
            raise _err(exc) from exc
        from ...storage.db import StoredObject

        aobj = s.execute(select(StoredObject).where(StoredObject.document_id == d.id, StoredObject.area == "analysis")
                         .order_by(StoredObject.created_at.desc())).scalars().first()
        if aobj is None:
            raise HTTPException(409, "document has not been analysed yet")
        a = svc.analysis_from_json(blobs.get(s, p.tenant_id, aobj.id))
        svc.touch(s, p, d, "source_view")
        segs = [{"id": seg.id, "label": seg.label, "text": seg.text} for seg in a.parsed.segments]
        return {"kind": d.kind, "segments": segs[:5000], "profile": (a.parsed.profile or {}).get("columns")}


@router.get("/{doc_id}/preview")
def preview(doc_id: str, version: int | None = Query(None), p: Principal = Depends(need(Perm.VIEW_FINDINGS))):
    with session(p.tenant_id) as s:
        try:
            d = svc.get_doc(s, p, doc_id)
            svc.require_content(p, d)
        except Exception as exc:
            raise _err(exc) from exc
        n = d.current_version if version is None else version
        if n == 0:
            raise HTTPException(403, "originals are not previewed here")
        v = s.execute(select(Version).where(Version.document_id == d.id, Version.number == n)).scalar_one_or_none()
        if v is None:
            raise HTTPException(404, "version not found")
        data = blobs.get(s, p.tenant_id, v.object_id)
        svc.touch(s, p, d, "preview")
    if d.kind in ("pdf", "image"):
        pages = (d.summary.get("meta") or {}).get("pages", 1)
        return {"kind": "pages", "pages": pages, "version": n}
    if d.kind == "xlsx":
        from openpyxl import load_workbook

        wb = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
        buf = io.StringIO()
        w = csv.writer(buf)
        for row in wb.active.iter_rows(values_only=True, max_row=2000):
            w.writerow(["" if c is None else c for c in row])
        return {"kind": "csv", "text": buf.getvalue(), "version": n}
    return {"kind": "csv" if d.kind == "csv" else "text", "text": data.decode("utf-8", "replace")[:400_000], "version": n}


@router.get("/{doc_id}/versions/{number}/pages/{page}.png")
def page_image(doc_id: str, number: int, page: int, p: Principal = Depends(need(Perm.VIEW_FINDINGS))):
    from ...formats.documents import page_png

    with session(p.tenant_id) as s:
        try:
            d = svc.get_doc(s, p, doc_id)
            svc.require_content(p, d)
        except Exception as exc:
            raise _err(exc) from exc
        if d.kind not in ("pdf", "image"):
            raise HTTPException(404, "not a paged document")
        if number == 0:
            if p.role not in ("reviewer", "privacy_officer"):
                raise HTTPException(403, "original pages are shown to reviewers only")
            try:
                svc.require_sensitive_content(s, p, d)
            except Exception as exc:
                raise _err(exc) from exc
        v = s.execute(select(Version).where(Version.document_id == d.id, Version.number == number)).scalar_one_or_none()
        if v is None:
            raise HTTPException(404, "version not found")
        data = blobs.get(s, p.tenant_id, v.object_id)
        svc.touch(s, p, d, "original_page_view" if number == 0 else "page_view")
    kind = d.kind if number == 0 else ("pdf" if d.kind == "pdf" else "image")
    return Response(page_png(data, kind, page), media_type="image/png", headers=NO_STORE)


class ApproveIn(BaseModel):
    note: str = Field("", max_length=500)


class ApproveCheckedIn(ApproveIn):
    expected_version: int = Field(ge=1)


def _approve_document(doc_id: str, body: ApproveIn, p: Principal, expected_version: int | None = None):
    with session(p.tenant_id, write_lock=True) as s:
        try:
            d = svc.get_doc(s, p, doc_id)
            if expected_version is not None and d.current_version != expected_version:
                raise svc.Conflict("Document version changed since the batch was selected; review it before approving.")
            a = svc.approve(s, p, d, body.note)
        except Exception as exc:
            raise _err(exc) from exc
        return {"state": d.state, "version": a.version, "sha256": a.sha256}


@router.post("/{doc_id}/approve")
def approve(doc_id: str, body: ApproveIn, p: Principal = Depends(need(Perm.APPROVE))):
    return _approve_document(doc_id, body, p)


@router.post("/{doc_id}/approve-checked")
def approve_checked(doc_id: str, body: ApproveCheckedIn, p: Principal = Depends(need(Perm.APPROVE))):
    return _approve_document(doc_id, body, p, body.expected_version)


class ExportIn(BaseModel):
    recipient: str = Field(min_length=2, max_length=200)
    purpose: str = Field("", max_length=300)

    @field_validator("recipient", mode="before")
    @classmethod
    def clean_recipient(cls, value):
        return value.strip() if isinstance(value, str) else value


@router.post("/{doc_id}/exports")
def create_export(doc_id: str, body: ExportIn, p: Principal = Depends(need(Perm.EXPORT))):
    try:
        e = svc.create_export(p.tenant_id, p, doc_id, body.recipient, body.purpose)
    except Exception as exc:
        raise _err(exc) from exc
    return {"id": e.id, "expires_at": e.expires_at.isoformat(), "fingerprinted": bool(e.fingerprint_tokens)}


@router.get("/exports/{export_id}/download")
def download(export_id: str, p: Principal = Depends(need(Perm.EXPORT))):
    with session(p.tenant_id) as s:
        try:
            data, name, d = svc.download_export(s, p, export_id)
        except Exception as exc:
            raise _err(exc) from exc
    media = {"pdf": "application/pdf", "image": "image/png", "csv": "text/csv", "json": "application/json"}.get(d.kind, "application/octet-stream")
    return Response(data, media_type=media, headers={**NO_STORE, "Content-Disposition": f'attachment; filename="{name}"'})


@router.get("/{doc_id}/original")
def original(doc_id: str, p: Principal = Depends(need(Perm.VIEW_ORIGINAL))):
    with session(p.tenant_id) as s:
        try:
            d = svc.get_doc(s, p, doc_id)
            data, name = svc.download_original(s, p, d)
        except Exception as exc:
            raise _err(exc) from exc
    return Response(data, media_type="application/octet-stream",
                    headers={**NO_STORE, "Content-Disposition": f'attachment; filename="original-{d.id[:8]}{d.extension}"'})


class ShredIn(BaseModel):
    reason: str = Field("", max_length=200)


@router.post("/{doc_id}/shred")
def shred(doc_id: str, body: ShredIn, p: Principal = Depends(need(Perm.SHRED))):
    with session(p.tenant_id, write_lock=True) as s:
        try:
            d = svc.get_doc(s, p, doc_id)
            n = svc.shred(s, p, d, body.reason)
        except Exception as exc:
            raise _err(exc) from exc
        return {"deleted": True, "keys_destroyed": n}


@router.post("/{doc_id}/reprocess", status_code=202)
def reprocess(doc_id: str, background: BackgroundTasks, p: Principal = Depends(need(Perm.REVIEW))):
    with session(p.tenant_id, write_lock=True) as s:
        try:
            d = svc.get_doc(s, p, doc_id)
            svc.require_content(p, d)
        except Exception as exc:
            raise _err(exc) from exc
        if d.state not in ("VERIFICATION_INCOMPLETE", "QUARANTINED"):
            raise HTTPException(409, f"document is {d.state}")
        svc.audit.record(s, p.tenant_id, p.user_id, p.role, "document.reprocess", d.id)
        has_analysis = bool(d.summary)
    background.add_task(svc.protect_stage if has_analysis and d.state == "VERIFICATION_INCOMPLETE" else svc.process,
                        p.tenant_id, doc_id)
    return {"id": doc_id}
