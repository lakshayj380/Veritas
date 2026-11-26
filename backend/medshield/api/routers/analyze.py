"""Playground: analyse pasted text live. Nothing is stored."""

from __future__ import annotations

import time

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from ...core.models import Route
from ...pipeline import analyze as run_analyze
from ...pipeline import default_engine, protect_and_verify
from ...protect.policy import PRESETS, get_policy
from ...security import alerts, audit
from ...security.auth import Principal
from ...security.rbac import Perm
from ...services import tenant_secret
from ...storage.db import session
from ..deps import need

router = APIRouter(prefix="/api", tags=["analyze"])


class AnalyzeIn(BaseModel):
    text: str = Field(min_length=1, max_length=50_000)
    policy: str = "research"


@router.get("/policies")
def policies():
    return [p.describe() for p in PRESETS.values()]


@router.post("/analyze")
def analyze(body: AnalyzeIn, p: Principal = Depends(need(Perm.PLAYGROUND))):
    if not alerts.rate_check(p.user_id, "analyze"):
        raise HTTPException(429, "Slow down: playground rate limit reached")
    try:
        policy = get_policy(body.policy)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    t0 = time.perf_counter()
    data = body.text.encode("utf-8")
    a = run_analyze(data, "text")
    t1 = time.perf_counter()
    prot, versions = protect_and_verify(data, a, policy, tenant_secret(p.tenant_id))
    t2 = time.perf_counter()
    with session(p.tenant_id) as s:
        # the user's own text is never written anywhere; only counts are audited
        audit.record(s, p.tenant_id, p.user_id, p.role, "playground.analyze", "", chars=len(body.text),
                     findings=len(a.findings), verification=versions[-1].report.outcome.value)
    return {
        "findings": [f.public_dict(include_text=True) for f in sorted(a.findings, key=lambda f: f.start)],
        "output": versions[-1].output.decode("utf-8"),
        "replacements": [r.__dict__ for r in prot.replacements],
        "versions": [{"number": v.number, "outcome": v.report.outcome.value, "actions": v.actions} for v in versions],
        "verification": versions[-1].report.to_dict(),
        "layers": default_engine().layers,
        "stats": {
            "detect_ms": round((t1 - t0) * 1000, 1), "protect_verify_ms": round((t2 - t1) * 1000, 1),
            "auto": sum(f.route is Route.AUTO for f in a.findings), "review": sum(f.route is Route.REVIEW for f in a.findings),
            "suggest": sum(f.route is Route.SUGGEST for f in a.findings),
        },
        "policy": policy.describe(),
    }
