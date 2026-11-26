"""Document lifecycle: the fail-closed state machine behind the API.

RECEIVED -> PROCESSING -> [REVIEW_PENDING] -> PROTECTING -> one of
    AWAITING_APPROVAL        verification passed, waiting for a privacy officer
    HITL_PENDING             verifier wants a human (or auto-fix exhausted)
    VERIFICATION_INCOMPLETE  a required check could not run: never released
    QUARANTINED              unsupported / malformed / timed-out input
AWAITING_APPROVAL -> APPROVED_FOR_EXPORT (bound to the version's SHA-256)
any -> deleted (live keys, ciphertext and document rows removed; audit kept)

Only APPROVED_FOR_EXPORT can produce a download, and only if the bytes on
disk still hash to what the approver approved.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import re
from dataclasses import asdict
from datetime import timedelta
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import sandbox
from .core.models import BBox, EntityType, Finding, ReviewStatus, Route, Segment
from .formats.base import Parsed, UnsupportedFormat
from .pipeline import Analysis, analyze, detect_kind, protect_and_verify, remediate, verify
from .config import settings
from .protect.policy import get_policy
from .security import alerts, audit
from .security.auth import Principal
from .security.crypto import open_sealed, seal
from .security.keys import provider
from .security.rbac import Perm, allowed, can_see_document_content
from .storage import blobs
from .storage.db import (Approval, Document, Export, FindingRow, StoredObject, User, Version, new_id, now, session)
from .verify.canary import CanarySet
from .verify.verifier import Issue, Outcome, Report, CheckResult

log = logging.getLogger("medshield.services")

EXT = {"text": ".txt", "csv": ".csv", "xlsx": ".xlsx", "json": ".json", "hl7": ".hl7", "pdf": ".pdf", "image": ".png"}


class Denied(PermissionError):
    pass


class Conflict(RuntimeError):
    def __init__(self, message: str, payload: dict | None = None):
        super().__init__(message)
        self.payload = payload or {}


class NotFound(LookupError):
    pass


# ------------------------------------------------------------ serialisation


def analysis_to_json(a: Analysis) -> bytes:
    def f2d(f: Finding) -> dict:
        d = asdict(f)
        d["entity_type"] = f.entity_type.value
        d["route"] = f.route.value
        d["review"] = f.review.value
        d["bbox"] = [b.as_list() for b in f.bbox]
        return d

    doc = {
        "kind": a.kind,
        "records": [[{"id": s.id, "text": s.text, "label": s.label, "type_hint": s.type_hint.value if s.type_hint else None}
                     for s in rec] for rec in a.parsed.records],
        "profile": a.parsed.profile,
        "meta": a.parsed.meta,
        "extra": a.extra,
        "findings": [f2d(f) for f in a.findings],
    }
    return json.dumps(doc, ensure_ascii=False, default=str).encode()


def analysis_from_json(raw: bytes) -> Analysis:
    d = json.loads(raw)
    records = [[Segment(s["id"], s["text"], s["label"], EntityType(s["type_hint"]) if s["type_hint"] else None) for s in rec]
               for rec in d["records"]]
    findings = []
    for x in d["findings"]:
        findings.append(Finding(
            entity_type=EntityType(x["entity_type"]), start=x["start"], end=x["end"], text=x["text"], score=x["score"],
            sources=x["sources"], reasons=x["reasons"], segment=x["segment"], route=Route(x["route"]),
            review=ReviewStatus(x["review"]), canonical=tuple(x["canonical"]) if x.get("canonical") else None,
            bbox=[BBox(int(b[0]), *b[1:]) for b in x["bbox"]], id=x["id"]))
    return Analysis(d["kind"], Parsed(records, d.get("profile"), d.get("meta") or {}), findings, d.get("extra") or {})


def report_from_dict(d: dict) -> Report:
    checks = [CheckResult(c["name"], c["required"], c["status"], c.get("detail", "")) for c in d.get("checks", [])]
    issues = [Issue(i.get("check", ""), i.get("severity", "review"), i.get("entity_type", ""), i.get("segment", ""),
                    i.get("start", -1), i.get("end", -1), i.get("page"), i.get("detail", "")) for i in d.get("issues", [])]
    return Report(Outcome(d["outcome"]), checks, issues)


# ------------------------------------------------------------ sandbox jobs


def job_analyze(data: bytes, kind: str) -> bytes:
    return analysis_to_json(analyze(data, kind))


def job_protect(data: bytes, analysis_json: bytes, policy_key: str, secret: bytes, salt: str):
    a = analysis_from_json(analysis_json)
    prot, versions = protect_and_verify(data, a, get_policy(policy_key), secret, salt)
    return ({"canaries": prot.canaries.to_dict(), "produced": sorted(prot.produced), "kept": sorted(prot.kept)},
            [(v.number, v.output, v.report.to_dict(), v.actions) for v in versions])


def job_resolve(kind: str, output: bytes, report: dict, ctx: dict, policy_key: str, secret: bytes):
    rep = report_from_dict(report)
    # Older verification reports recorded hidden-text findings without page
    # coordinates. Reinspect the saved PDF before attempting redaction; never
    # silently treat a finding without a location as having been removed.
    if kind == "pdf" and any(i.entity_type == "HIDDEN_TEXT" and "@box [" not in i.detail for i in rep.issues):
        import pymupdf
        from .formats.documents import _pdf_structure

        doc = pymupdf.open(stream=output, filetype="pdf")
        try:
            check = next(c for c in _pdf_structure(doc, output) if c.name == "hidden_text")
        finally:
            doc.close()
        if not check.issues:
            raise ValueError("Cannot locate previously flagged hidden text; reprocess or review the document")
        rep.issues = [i for i in rep.issues if i.entity_type != "HIDDEN_TEXT"] + check.issues
    for i in rep.issues:
        i.severity = "leak"  # reviewer asked to redact every flagged region
    out, actions = remediate(kind, output, rep)
    canaries = CanarySet.from_dict(secret, ctx["canaries"])
    new = verify(kind, out, canaries, get_policy(policy_key), set(ctx["produced"]), set(ctx["kept"]))
    return out, new.to_dict(), actions


# ------------------------------------------------------------------ helpers


def tenant_secret(tenant: str) -> bytes:
    return provider().derive(f"surrogate:{tenant}")


def seal_filename(tenant: str, doc_id: str, filename: str) -> tuple[bytes, bytes]:
    sealed = seal(tenant, doc_id, "filename", filename.encode())
    return sealed.ciphertext, sealed.key_version.to_bytes(2, "big") + sealed.wrapped_dek


def open_filename(doc: Document) -> str:
    if not doc.filename_enc:
        return "(shredded)"
    v = int.from_bytes(doc.filename_key[:2], "big")
    return open_sealed(doc.tenant_id, doc.id, "filename", doc.filename_enc, doc.filename_key[2:], v).decode()


def get_doc(s: Session, p: Principal, doc_id: str) -> Document:
    doc = s.get(Document, doc_id)
    if doc is None or doc.tenant_id != p.tenant_id:
        raise NotFound("document not found")
    return doc


def touch(s: Session, p: Principal, doc: Document, action: str) -> None:
    """Every content access is audited; honeytoken access raises an alert."""
    audit.record(s, p.tenant_id, p.user_id, p.role, f"document.{action}", doc.id)
    if doc.honeytoken:
        alerts.raise_alert(s, p.tenant_id, "high", "honeytoken_access", p.user_id, doc.id, action=action,
                           message="A decoy patient record that no legitimate workflow uses was accessed.")


def require(p: Principal, perm: Perm) -> None:
    if not allowed(p.role, perm):
        raise Denied(f"role '{p.role}' lacks permission '{perm.value}'")


class Gone(LookupError):
    pass


def require_content(p: Principal, doc: Document) -> None:
    if not can_see_document_content(p.role, p.user_id, doc.owner_id, doc.reviewer_id):
        raise Denied("not authorised for this document")
    require_not_shredded(doc)


def require_not_shredded(doc: Document) -> None:
    if doc.state == "SHREDDED":
        raise Gone("document was crypto-shredded; its content no longer exists in readable form")


def require_sensitive_content(s: Session, p: Principal, doc: Document) -> None:
    """Original text, findings and page previews share the workspace policy."""
    require_content(p, doc)
    if stepup_required(s, doc.tenant_id) and not p.stepped_up:
        raise Denied("step-up authentication required")


def _set_state(s: Session, doc: Document | None, state: str, reason: str = "") -> None:
    if doc is None:  # deleted while a background job was running
        return
    doc.state, doc.state_reason, doc.updated_at = state, reason, now()
    audit.record(s, doc.tenant_id, "system", "system", "document.state", doc.id, "success", state=state, reason=reason)


def _summarise(analysis: Analysis) -> dict:
    by_type: dict[str, int] = {}
    by_route: dict[str, int] = {}
    for f in analysis.findings:
        by_type[f.entity_type.value] = by_type.get(f.entity_type.value, 0) + 1
        by_route[f.route.value] = by_route.get(f.route.value, 0) + 1
    meta = dict(analysis.extra.get("meta") or analysis.parsed.meta or {})
    return {"by_type": by_type, "by_route": by_route, "total": len(analysis.findings),
            "profile": (analysis.parsed.profile or {}).get("columns"), "meta": meta}


# ---------------------------------------------------------------- workflow


def create_document(s: Session, p: Principal, filename: str, data: bytes, policy: str, purpose: str,
                    reviewer_id: str | None = None, honeytoken: bool = False) -> Document:
    require(p, Perm.UPLOAD)
    get_policy(policy)
    kind = detect_kind(filename, data)
    doc_id = new_id()
    fn_enc, fn_key = seal_filename(p.tenant_id, doc_id, os.path.basename(filename)[:200])
    if reviewer_id is None:
        rev = s.execute(select(User).where(User.tenant_id == p.tenant_id, User.role == "reviewer", User.active)).scalars().first()
        reviewer_id = rev.id if rev else None
    doc = Document(id=doc_id, tenant_id=p.tenant_id, owner_id=p.user_id, reviewer_id=reviewer_id, filename_enc=fn_enc,
                   filename_key=fn_key, extension=EXT[kind], kind=kind, policy=policy, purpose=purpose[:300],
                   state="RECEIVED", size=len(data), honeytoken=honeytoken, summary={})
    s.add(doc)
    s.flush()
    obj = blobs.put(s, p.tenant_id, doc.id, "originals", data)
    s.add(Version(tenant_id=p.tenant_id, document_id=doc.id, number=0, role="original", object_id=obj.id,
                  sha256=obj.sha256, created_by=p.user_id))
    audit.record(s, p.tenant_id, p.user_id, p.role, "document.upload", doc.id, kind=kind, policy=policy, size=len(data))
    return doc


def process(tenant: str, doc_id: str) -> None:
    """Analyse an uploaded document (runs in the background)."""
    with session(tenant, write_lock=True) as s:
        doc = s.get(Document, doc_id)
        if doc is None:
            return
        _set_state(s, doc, "PROCESSING")
        orig = s.execute(select(Version).where(Version.document_id == doc_id, Version.number == 0)).scalar_one()
        data = blobs.get(s, tenant, orig.object_id)
        kind = doc.kind
    try:
        analysis_json = sandbox.run(job_analyze, data, kind)
    except (UnsupportedFormat, sandbox.SandboxTimeout, ValueError, RuntimeError) as exc:
        with session(tenant, write_lock=True) as s:
            _set_state(s, s.get(Document, doc_id), "QUARANTINED", f"{type(exc).__name__}: {str(exc)[:200]}")
        return
    except Exception as exc:  # fail closed on anything unexpected
        log.exception("analysis failed")
        with session(tenant, write_lock=True) as s:
            _set_state(s, s.get(Document, doc_id), "QUARANTINED", f"processing error ({type(exc).__name__})")
        return
    try:
        analysis = analysis_from_json(analysis_json)
        pending = _store_analysis(tenant, doc_id, analysis, analysis_json)
    except Exception as exc:
        log.exception("storing analysis failed")
        with session(tenant, write_lock=True) as s:
            _set_state(s, s.get(Document, doc_id), "QUARANTINED", f"processing error ({type(exc).__name__})")
        return
    if not pending:
        protect_stage(tenant, doc_id)


def _store_analysis(tenant: str, doc_id: str, analysis: Analysis, analysis_json: bytes) -> bool:
    with session(tenant, write_lock=True) as s:
        doc = s.get(Document, doc_id)
        if doc is None:
            return True  # deleted meanwhile: nothing left to protect
        blobs.put(s, tenant, doc_id, "analysis", analysis_json)
        for f in analysis.findings:
            s.add(FindingRow(tenant_id=tenant, document_id=doc_id, key=f.id, entity_type=f.entity_type.value,
                             category=f.category, score=round(f.score, 3), route=f.route.value, review=f.review.value,
                             segment=f.segment, start=f.start, end=f.end, bbox=[b.as_list() for b in f.bbox],
                             sources=sorted(set(f.sources)), reasons=f.reasons))
        doc.summary = _summarise(analysis)
        audit.record(s, tenant, "system", "system", "document.analyzed", doc_id, findings=len(analysis.findings),
                     pending_review=sum(f.review is ReviewStatus.PENDING for f in analysis.findings))
        if any(f.review is ReviewStatus.PENDING for f in analysis.findings):
            _set_state(s, doc, "REVIEW_PENDING", "Uncertain detections need a human decision before protection")
            return True
    return False


def _effective_findings(s: Session, doc: Document, analysis: Analysis) -> list[Finding]:
    rows = {r.key: r for r in s.execute(select(FindingRow).where(FindingRow.document_id == doc.id)).scalars()}
    seg_text = {seg.id: seg.text for seg in analysis.parsed.segments}
    out = []
    for f in analysis.findings:
        r = rows.get(f.id)
        if r is not None:
            f.review = ReviewStatus(r.review)
        out.append(f)
    for r in rows.values():
        if r.manual:
            text = seg_text.get(r.segment, "")[r.start : r.end] if r.start >= 0 else ""
            out.append(Finding(EntityType(r.entity_type), r.start, r.end, text, 1.0, ["reviewer"], ["Added by reviewer"],
                               r.segment, Route.REVIEW, ReviewStatus.CONFIRMED, None,
                               [BBox(int(b[0]), *b[1:]) for b in r.bbox], r.key))
    return out


def protect_stage(tenant: str, doc_id: str, actor: str = "system") -> None:
    with session(tenant, write_lock=True) as s:
        doc = s.get(Document, doc_id)
        if doc is None:
            return
        _set_state(s, doc, "PROTECTING")
        orig = s.execute(select(Version).where(Version.document_id == doc_id, Version.number == 0)).scalar_one()
        data = blobs.get(s, tenant, orig.object_id)
        aobj = s.execute(select(StoredObject).where(StoredObject.document_id == doc_id, StoredObject.area == "analysis")
                         .order_by(StoredObject.created_at.desc())).scalars().first()
        analysis = analysis_from_json(blobs.get(s, tenant, aobj.id))
        analysis.findings = _effective_findings(s, doc, analysis)
        policy = doc.policy
        start_number = (s.execute(select(Version.number).where(Version.document_id == doc_id)
                                  .order_by(Version.number.desc())).scalars().first() or 0)
    try:
        ctx, versions = sandbox.run(job_protect, data, analysis_to_json(analysis), policy, tenant_secret(tenant), "")
    except Exception as exc:
        log.exception("protection failed")
        with session(tenant, write_lock=True) as s:
            _set_state(s, s.get(Document, doc_id), "VERIFICATION_INCOMPLETE", f"protection error ({type(exc).__name__})")
        return
    with session(tenant, write_lock=True) as s:
        doc = s.get(Document, doc_id)
        if doc is None:
            return
        blobs.put(s, tenant, doc_id, "meta", json.dumps(ctx).encode())
        prev = 0
        for number, output, report, actions in versions:
            n = start_number + number
            obj = blobs.put(s, tenant, doc_id, "candidates", output)
            s.add(Version(tenant_id=tenant, document_id=doc_id, number=n, role="candidate" if number == 1 else "remediated",
                          parent=prev, object_id=obj.id, sha256=obj.sha256, outcome=report["outcome"], report=report,
                          actions=actions, created_by=actor))
            audit.record(s, tenant, actor, "system", "document.verified", doc_id, "success", version=n,
                         verification=report["outcome"], coverage=report["coverage"])
            prev = n
        doc.current_version = prev
        _state_from_outcome(s, doc, versions[-1][2]["outcome"], len(versions))


def _state_from_outcome(s: Session, doc: Document, outcome: str, attempts: int) -> None:
    if outcome == Outcome.PASSED.value:
        _set_state(s, doc, "AWAITING_APPROVAL", "All required checks passed with no blocking findings")
    elif outcome == Outcome.HITL.value:
        _set_state(s, doc, "HITL_PENDING", "Verifier flagged possible residual identifiers for a human decision")
    elif outcome == Outcome.LEAK.value:
        _set_state(s, doc, "HITL_PENDING", f"Leak persisted after {attempts - 1} automatic remediation attempt(s)")
    else:
        _set_state(s, doc, "VERIFICATION_INCOMPLETE", "A required verification check could not run; release is blocked")


def review_decisions(s: Session, p: Principal, doc: Document, decisions: list[dict], additions: list[dict], note: str) -> int:
    require(p, Perm.REVIEW)
    if p.role == "reviewer" and doc.reviewer_id != p.user_id:
        raise Denied("document is assigned to another reviewer")
    if doc.state not in ("REVIEW_PENDING", "HITL_PENDING", "AWAITING_APPROVAL"):
        raise Conflict(f"document is {doc.state}")
    touch(s, p, doc, "review")
    rows = {r.id: r for r in s.execute(select(FindingRow).where(FindingRow.document_id == doc.id)).scalars()}
    changed = 0
    for d in decisions:
        r = rows.get(d.get("finding_id"))
        if r is None:
            continue
        r.review = ReviewStatus.CONFIRMED.value if d["decision"] == "confirm" else ReviewStatus.REJECTED.value
        r.decided_by, r.decided_at = p.user_id, now()
        changed += 1
    for i, a in enumerate(additions):
        et = EntityType(a["entity_type"])
        s.add(FindingRow(tenant_id=doc.tenant_id, document_id=doc.id, key=f"manual:{new_id()[:8]}", entity_type=et.value,
                         category="manual", score=1.0, route="review", review="confirmed", segment=a.get("segment", "p1"),
                         start=int(a.get("start", -1)), end=int(a.get("end", -1)), bbox=a.get("bbox") or [],
                         sources=["reviewer"], reasons=["Added by reviewer"], manual=True, decided_by=p.user_id,
                         decided_at=now()))
        changed += 1
    audit.record(s, doc.tenant_id, p.user_id, p.role, "review.decisions", doc.id, decisions=len(decisions),
                 additions=len(additions), note=note[:300])
    return changed


def pending_count(s: Session, doc_id: str) -> int:
    return len(s.execute(select(FindingRow.id).where(FindingRow.document_id == doc_id, FindingRow.review == "pending")).all())


def resolve_verification(tenant: str, p: Principal, doc_id: str, action: str, justification: str, *,
                         expected_version: int | None = None, expected_sha256: str | None = None) -> None:
    with session(tenant, write_lock=True) as s:
        doc = get_doc(s, p, doc_id)
        require(p, Perm.REVIEW)
        require_content(p, doc)
        if doc.state != "HITL_PENDING":
            raise Conflict(f"document is {doc.state}")
        ver = s.execute(select(Version).where(Version.document_id == doc_id, Version.number == doc.current_version)).scalar_one()
        if expected_version is not None:
            require_sensitive_content(s, p, doc)
            if ver.number != expected_version or ver.sha256 != expected_sha256:
                raise Conflict("Document version changed since the batch was selected; review it individually.")
            if not (ver.report or {}).get("issues"):
                raise Conflict("No flagged regions are available for automatic redaction; review this document individually.")
        touch(s, p, doc, "resolve")
        if action == "dismiss":
            if ver.outcome != Outcome.HITL.value:
                raise Conflict("only review-level flags can be dismissed; leaks must be redacted")
            if len(justification.strip()) < 10:
                raise Conflict("a justification of at least 10 characters is required")
            audit.record(s, tenant, p.user_id, p.role, "review.dismiss_flags", doc_id, version=ver.number,
                         justification=justification[:500])
            _set_state(s, doc, "AWAITING_APPROVAL", "Reviewer dismissed review-level flags with justification")
            return
        output = blobs.get(s, tenant, ver.object_id)
        ctx_obj = s.execute(select(StoredObject).where(StoredObject.document_id == doc_id, StoredObject.area == "meta")
                            .order_by(StoredObject.created_at.desc())).scalars().first()
        ctx = json.loads(blobs.get(s, tenant, ctx_obj.id))
        kind, policy, report, number = doc.kind, doc.policy, ver.report, ver.number
    out, new_report, actions = sandbox.run(job_resolve, kind, output, report, ctx, policy, tenant_secret(tenant))
    with session(tenant, write_lock=True) as s:
        doc = get_doc(s, p, doc_id)
        if expected_version is not None:
            require_sensitive_content(s, p, doc)
            current = s.execute(select(Version).where(Version.document_id == doc_id, Version.number == doc.current_version)).scalar_one()
            if doc.state != "HITL_PENDING" or current.number != expected_version or current.sha256 != expected_sha256:
                raise Conflict("Document changed while its flags were being processed; review it individually.")
        obj = blobs.put(s, tenant, doc_id, "candidates", out)
        s.add(Version(tenant_id=tenant, document_id=doc_id, number=number + 1, role="reviewed", parent=number,
                      object_id=obj.id, sha256=obj.sha256, outcome=new_report["outcome"], report=new_report,
                      actions=actions, created_by=p.user_id))
        doc.current_version = number + 1
        audit.record(s, tenant, p.user_id, p.role, "review.redact_flags", doc_id, version=number + 1,
                     verification=new_report["outcome"])
        _state_from_outcome(s, doc, new_report["outcome"], 1)


def approve(s: Session, p: Principal, doc: Document, note: str) -> Approval:
    require(p, Perm.APPROVE)
    if doc.state != "AWAITING_APPROVAL":
        raise Conflict(f"document is {doc.state}; only verified documents can be approved")
    if doc.owner_id == p.user_id and _dual_control(s, doc.tenant_id):
        raise Denied("This workspace requires a second person to approve releases. Ask another privacy officer, "
                     "or turn off two-person approval in Settings.")
    ver = s.execute(select(Version).where(Version.document_id == doc.id, Version.number == doc.current_version)).scalar_one()
    if ver.outcome != Outcome.PASSED.value and not _dismissed(s, doc.id, ver.number):
        raise Conflict("current version did not pass verification")
    a = Approval(tenant_id=doc.tenant_id, document_id=doc.id, version=ver.number, sha256=ver.sha256, approver_id=p.user_id,
                 note=note[:500])
    s.add(a)
    _set_state(s, doc, "APPROVED_FOR_EXPORT", f"Approved v{ver.number} ({ver.sha256[:12]})")
    audit.record(s, doc.tenant_id, p.user_id, p.role, "document.approve", doc.id, version=ver.number, sha256=ver.sha256)
    return a


def stepup_required(s: Session, tenant: str) -> bool:
    from .storage.db import Tenant

    t = s.get(Tenant, tenant)
    return True if t is None else bool(t.stepup_required)


def _dual_control(s: Session, tenant: str) -> bool:
    from .storage.db import Tenant

    t = s.get(Tenant, tenant)
    return True if t is None else bool(t.dual_control)


def delete_documents(s: Session, tenant: str, doc_ids: list[str]) -> int:
    """Permanently remove documents: keys and ciphertext destroyed, rows deleted (audit trail kept)."""
    from .storage.db import Alert as _Alert

    n = 0
    for doc_id in doc_ids:
        doc = s.get(Document, doc_id)
        if doc is None or doc.tenant_id != tenant:
            continue
        blobs.shred_document(s, tenant, doc_id)
        for model in (FindingRow, Version, Approval, Export):
            s.query(model).filter_by(tenant_id=tenant, document_id=doc_id).delete()
        s.query(_Alert).filter_by(tenant_id=tenant, target=doc_id).delete()
        s.delete(doc)
        n += 1
    s.flush()
    return n


def _dismissed(s: Session, doc_id: str, number: int) -> bool:
    from .storage.db import AuditEvent

    evs = s.execute(select(AuditEvent).where(AuditEvent.target == doc_id, AuditEvent.action == "review.dismiss_flags")).scalars()
    return any(e.details.get("version") == number for e in evs)


def create_export(tenant: str, p: Principal, doc_id: str, recipient: str, purpose: str) -> Export:
    with session(tenant, write_lock=True) as s:
        require(p, Perm.EXPORT)
        doc = get_doc(s, p, doc_id)
        if p.role == "clinician" and doc.owner_id != p.user_id:
            raise Denied("not authorised for this document")
        if doc.state != "APPROVED_FOR_EXPORT":
            raise Conflict(f"document is {doc.state}; only approved versions can be exported")
        if not alerts.rate_check(p.user_id, "export"):
            alerts.raise_alert(s, tenant, "medium", "export_rate", p.user_id, doc_id, message="Unusual export volume")
            raise Denied("export rate limit reached; security has been notified")
        appr = s.execute(select(Approval).where(Approval.document_id == doc_id).order_by(Approval.created_at.desc())).scalars().first()
        ver = s.execute(select(Version).where(Version.document_id == doc_id, Version.number == appr.version)).scalar_one()
        approved_bytes = blobs.get(s, tenant, ver.object_id)
        if hashlib.sha256(approved_bytes).hexdigest() != appr.sha256:
            alerts.raise_alert(s, tenant, "high", "integrity_mismatch", p.user_id, doc_id)
            raise Conflict("approved version no longer matches its approval hash; export blocked")
        touch(s, p, doc, "export")
        policy = get_policy(doc.policy)
        orig = s.execute(select(Version).where(Version.document_id == doc_id, Version.number == 0)).scalar_one()
        data = blobs.get(s, tenant, orig.object_id)
        aobj = s.execute(select(StoredObject).where(StoredObject.document_id == doc_id, StoredObject.area == "analysis")
                         .order_by(StoredObject.created_at.desc())).scalars().first()
        analysis = analysis_from_json(blobs.get(s, tenant, aobj.id))
        analysis.findings = _effective_findings(s, doc, analysis)
    tokens: list[str] = []
    out = approved_bytes
    if policy.fingerprint and recipient:
        # recipient-specific surrogates: the export is unique, so a leak can be traced to its recipient
        ctx, versions = sandbox.run(job_protect, data, analysis_to_json(analysis), doc.policy, tenant_secret(tenant),
                                    f"recipient:{recipient.lower().strip()}")
        number, out, report, _ = versions[-1]
        if report["outcome"] not in (Outcome.PASSED.value, ver.outcome):
            checks_diag = []
            for check in report.get("checks", []):
                if isinstance(check, dict):
                    checks_diag.append({"name": check.get("name", ""), "status": check.get("status", "error"),
                                        "issues": check.get("issues", 0) if isinstance(check.get("issues", 0), int) else 0})
            diag_payload = {
                "outcome": report.get("outcome"),
                "checks": checks_diag,
            }
            raise Conflict("The recipient-specific file needs further privacy review and cannot be downloaded yet.",
                           payload={"verification": diag_payload})
        tokens = [t for t in ctx["produced"] if re.fullmatch(r"[A-Za-zऀ-ൿ]{3,}", t)]
    with session(tenant, write_lock=True) as s:
        current = get_doc(s, p, doc_id)
        if current.state != "APPROVED_FOR_EXPORT" or current.current_version != appr.version:
            raise Conflict("document changed while creating the export; try again")
        obj = blobs.put(s, tenant, doc_id, "exports", out)
        exp = Export(tenant_id=tenant, document_id=doc_id, version=appr.version, object_id=obj.id, sha256=obj.sha256,
                     recipient=recipient[:200], purpose=purpose[:300], fingerprint_tokens=sorted(set(tokens)),
                     created_by=p.user_id, expires_at=now() + timedelta(minutes=settings().export_link_minutes))
        s.add(exp)
        s.flush()
        audit.record(s, tenant, p.user_id, p.role, "export.create", doc_id, export=exp.id, version=appr.version,
                     recipient=recipient[:80], fingerprinted=bool(tokens))
        return exp


def download_export(s: Session, p: Principal, export_id: str) -> tuple[bytes, str, Document]:
    exp = s.get(Export, export_id)
    if exp is None or exp.tenant_id != p.tenant_id:
        raise NotFound("export not found")
    if exp.created_by != p.user_id and p.role != "privacy_officer":
        raise Denied("export link belongs to another user")
    expires = exp.expires_at if exp.expires_at.tzinfo else exp.expires_at.replace(tzinfo=now().tzinfo)
    if expires < now():
        raise Conflict("export link expired; create a new export")
    if not alerts.rate_check(p.user_id, "download"):
        alerts.raise_alert(s, p.tenant_id, "medium", "download_rate", p.user_id, exp.document_id)
        raise Denied("download rate limit reached")
    doc = s.get(Document, exp.document_id)
    if doc is None or doc.state != "APPROVED_FOR_EXPORT":
        raise Conflict(f"document is {doc.state if doc else 'missing'}; export download is revoked")
    try:
        data = blobs.get(s, p.tenant_id, exp.object_id)
    except Exception as e:
        alerts.raise_alert(s, p.tenant_id, "critical", "export_storage_tamper", p.user_id, exp.document_id)
        raise Conflict("export file integrity verification failed; download blocked") from e
    if hashlib.sha256(data).hexdigest() != exp.sha256:
        alerts.raise_alert(s, p.tenant_id, "high", "export_integrity_mismatch", p.user_id, exp.document_id)
        raise Conflict("export file integrity verification failed; download blocked")
    exp.downloads += 1
    touch(s, p, doc, "download")
    return data, f"medshield-{doc.id[:8]}-{doc.policy}{doc.extension}", doc


def download_original(s: Session, p: Principal, doc: Document) -> tuple[bytes, str]:
    require(p, Perm.VIEW_ORIGINAL)
    if not p.stepped_up and stepup_required(s, doc.tenant_id):
        raise Denied("step-up authentication required")
    require_not_shredded(doc)
    if not alerts.rate_check(p.user_id, "original"):
        alerts.raise_alert(s, p.tenant_id, "high", "original_rate", p.user_id, doc.id)
        raise Denied("rate limit reached")
    orig = s.execute(select(Version).where(Version.document_id == doc.id, Version.number == 0)).scalar_one()
    touch(s, p, doc, "original_download")
    return blobs.get(s, p.tenant_id, orig.object_id), open_filename(doc)


def shred(s: Session, p: Principal, doc: Document, reason: str) -> int:
    require(p, Perm.SHRED)
    if not p.stepped_up and stepup_required(s, doc.tenant_id):
        raise Denied("step-up authentication required")
    require_not_shredded(doc)
    keys = s.query(StoredObject).filter_by(tenant_id=p.tenant_id, document_id=doc.id).count()
    audit.record(s, p.tenant_id, p.user_id, p.role, "document.delete", doc.id, keys_destroyed=keys, reason=reason[:200])
    delete_documents(s, p.tenant_id, [doc.id])
    return keys


# ------------------------------------------------------------ investigation


def trace_leak(s: Session, p: Principal, text: str, file_sha256: str | None = None) -> list[dict]:
    require(p, Perm.TRACE_LEAK)
    words = {w.lower() for w in re.findall(r"[A-Za-zऀ-ൿ]{3,}", text)}
    out = []
    for e in s.execute(select(Export).where(Export.tenant_id == p.tenant_id)).scalars():
        toks = {t.lower() for t in e.fingerprint_tokens}
        if not toks:
            continue
        hit = words & toks
        exact = bool(file_sha256 and e.sha256 == file_sha256)
        if hit or exact:
            out.append({"export_id": e.id, "document_id": e.document_id, "recipient": e.recipient, "purpose": e.purpose,
                        "created_at": e.created_at.isoformat(), "matched_tokens": len(hit), "fingerprint_size": len(toks),
                        "confidence": round(len(hit) / len(toks), 3), "exact_file_match": exact})
    out.sort(key=lambda r: (-int(r["exact_file_match"]), -r["confidence"], -r["matched_tokens"]))
    audit.record(s, p.tenant_id, p.user_id, p.role, "security.trace", "", candidates=len(out))
    return out[:5]


def breach_drill(s: Session, p: Principal, probe: str) -> dict:
    """What an attacker with a full database dump and the disk would see."""
    require(p, Perm.BREACH_DRILL)
    from .config import settings
    from sqlalchemy import text as sql

    probe = probe.strip()
    if len(probe) < 3:
        raise Conflict("probe must be at least 3 characters")
    needles = [probe.encode("utf-8"), probe.lower().encode(), probe.upper().encode(), probe.encode("utf-16-le")]
    hits: dict[str, int] = {}
    # database contents, table by table
    for table in ("documents", "findings", "document_versions", "object_keys", "approvals", "exports", "audit_events",
                  "security_alerts", "users"):
        rows = s.execute(sql(f"SELECT * FROM {table}")).fetchall()
        blob = "\n".join(repr(tuple(r)) for r in rows).encode("utf-8", "ignore")
        hits[f"db:{table}"] = sum(blob.count(n) for n in needles)
    # raw database file and encrypted blobs on disk
    data_dir = settings().data_dir
    files = list((data_dir / "blobs").rglob("*.bin")) if (data_dir / "blobs").exists() else []
    hits["disk:encrypted_blobs"] = sum(sum(f.read_bytes().count(n) for n in needles) for f in files)
    dbfile = data_dir / "medshield.db"
    if dbfile.exists():
        raw = dbfile.read_bytes() + (Path(str(dbfile) + "-wal").read_bytes() if Path(str(dbfile) + "-wal").exists() else b"")
        hits["disk:database_file"] = sum(raw.count(n) for n in needles)
    sample_doc = s.execute(select(Document).where(Document.tenant_id == p.tenant_id)).scalars().first()
    sample_key = s.execute(select(StoredObject).where(StoredObject.tenant_id == p.tenant_id)).scalars().first()
    sample = {}
    if sample_doc is not None:
        sample["documents.filename_enc"] = sample_doc.filename_enc[:24].hex() + "…"
        sample["documents.summary"] = {k: sample_doc.summary.get(k) for k in ("total", "by_route")}
    if sample_key is not None:
        sample["object_keys.wrapped_dek"] = sample_key.wrapped_dek[:24].hex() + "…"
        sample["blob_first_bytes"] = blobs.raw(p.tenant_id, sample_key.area, sample_key.id)[:24].hex() + "…"
    audit.record(s, p.tenant_id, p.user_id, p.role, "security.breach_drill", "", files=len(files))
    return {"probe_length": len(probe), "hits": hits, "total_hits": sum(hits.values()), "encrypted_files": len(files),
            "samples": sample, "key_provider": provider().name,
            "explanation": "Plaintext search for the probe across every table, the raw database file and every "
                           "stored blob. Patient values exist only inside AES-256-GCM ciphertext whose keys are "
                           "wrapped by a tenant key that is not in the database."}
