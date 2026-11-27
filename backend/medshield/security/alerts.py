"""Security alerting: honeytokens, rate anomalies, cross-tenant probes."""

from __future__ import annotations

import os
import threading
import time
from collections import defaultdict, deque

from sqlalchemy.orm import Session

from ..storage.db import Alert
from . import audit

_lock = threading.Lock()
_windows: dict[tuple[str, str], deque] = defaultdict(deque)

#: action -> (max events, window seconds)
LIMITS = {
    "export": (10, 600),
    "download": (20, 600),
    "original": (5, 600),
    "login_fail": (5, 300),
    "analyze": (120, 60),
    "trace": (30, 600),
    "signup": (5, 3600),
    "password": (5, 900),
}


def raise_alert(s: Session, tenant: str, severity: str, rule: str, actor_id: str, target: str, **details) -> Alert:
    a = Alert(tenant_id=tenant, severity=severity, rule=rule, actor_id=actor_id, target=target, details=details)
    s.add(a)
    s.flush()
    audit.record(s, tenant, actor_id, "system", "security.alert", target, "raised", rule=rule, severity=severity)
    return a


def rate_check(key: str, action: str) -> bool:
    """Sliding-window limiter. Returns False when the limit is exceeded."""
    if os.environ.get("MEDSHIELD_DISABLE_RATE_LIMITS") == "1":
        return True
    limit, window = LIMITS[action]
    t = time.time()
    with _lock:
        q = _windows[(key, action)]
        while q and q[0] < t - window:
            q.popleft()
        if len(q) >= limit:
            return False
        q.append(t)
        return True


def reset_limits() -> None:
    with _lock:
        _windows.clear()
