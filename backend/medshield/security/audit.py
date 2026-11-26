"""Tamper-evident audit log: an append-only hash chain per tenant.

``hash_n = SHA-256(hash_{n-1} || canonical(event_n))``. Editing, deleting or
re-ordering any past event breaks every later hash, which ``verify_chain``
reports with the first broken sequence number. Details are passed through the
log scrubber, so identifiers never enter the audit trail.

Concurrency: events are *recorded* inside the caller's transaction (so an
action and its audit event commit together) and *sealed* into the chain right
after commit by :func:`seal`, which assigns sequence numbers and hashes in
insertion order under a lock (a process lock, plus a PostgreSQL advisory lock
across processes). Two requests can therefore never claim the same position
in the chain, and a ``UNIQUE(tenant_id, seq)`` constraint makes any violation
fail loudly instead of silently corrupting the chain.
"""

from __future__ import annotations

import hashlib
import json
import threading
from datetime import datetime

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from ..storage.db import AuditEvent, now
from .logscrub import scrub_obj

GENESIS = "0" * 64
_seal_lock = threading.Lock()


def _canonical(e: AuditEvent) -> str:
    ts = e.ts.isoformat() if isinstance(e.ts, datetime) else str(e.ts)
    return json.dumps({"tenant": e.tenant_id, "seq": e.seq, "ts": ts.replace("+00:00", ""), "actor": e.actor_id,
                       "role": e.actor_role, "action": e.action, "target": e.target, "outcome": e.outcome,
                       "details": e.details}, sort_keys=True, separators=(",", ":"), default=str)


def record(s: Session, tenant: str, actor_id: str, actor_role: str, action: str, target: str = "",
           outcome: str = "success", **details) -> AuditEvent:
    ev = AuditEvent(tenant_id=tenant, seq=None, ts=now().replace(microsecond=0, tzinfo=None), actor_id=actor_id,
                    actor_role=actor_role, action=action, target=target, outcome=outcome,
                    details=scrub_obj(details), prev_hash="", hash="")
    s.add(ev)
    s.flush()
    s.info.setdefault("audit_tenants", set()).add(tenant)  # sealed by storage.db.session() after commit
    return ev


def seal(tenant: str) -> int:
    """Chain every recorded-but-unsealed event of a tenant, in insertion order."""
    from ..config import settings
    from ..storage.db import session

    with _seal_lock:
        with session(tenant, seal_audit=False) as s:
            if settings().is_postgres:
                s.execute(text("SELECT pg_advisory_xact_lock(hashtext(:t))"), {"t": "audit:" + tenant})
            pending = s.execute(select(AuditEvent).where(AuditEvent.tenant_id == tenant, AuditEvent.seq.is_(None))
                                .order_by(AuditEvent.id)).scalars().all()
            if not pending:
                return 0
            last = s.execute(select(AuditEvent).where(AuditEvent.tenant_id == tenant, AuditEvent.seq.is_not(None))
                             .order_by(AuditEvent.seq.desc()).limit(1)).scalar_one_or_none()
            prev = last.hash if last else GENESIS
            seq = last.seq if last else 0
            for ev in pending:
                seq += 1
                ev.seq = seq
                ev.prev_hash = prev
                ev.hash = hashlib.sha256((prev + _canonical(ev)).encode()).hexdigest()
                prev = ev.hash
            return len(pending)


def verify_chain(s: Session, tenant: str) -> dict:
    seal(tenant)
    events = s.execute(select(AuditEvent).where(AuditEvent.tenant_id == tenant, AuditEvent.seq.is_not(None))
                       .order_by(AuditEvent.seq)).scalars().all()
    pending = s.execute(select(func.count()).select_from(AuditEvent)
                        .where(AuditEvent.tenant_id == tenant, AuditEvent.seq.is_(None))).scalar() or 0
    prev = GENESIS
    for i, e in enumerate(events, start=1):
        if e.seq != i or e.prev_hash != prev:
            return {"valid": False, "events": len(events), "broken_at": e.seq, "reason": "sequence or link broken"}
        expect = hashlib.sha256((prev + _canonical(e)).encode()).hexdigest()
        if expect != e.hash:
            return {"valid": False, "events": len(events), "broken_at": e.seq, "reason": "event content altered"}
        prev = e.hash
    return {"valid": True, "events": len(events), "head": prev, "pending": pending}
