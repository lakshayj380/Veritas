"""Phase 7 Worker Sandbox Isolation Tests.

Test matrix:
1. Application credentials and signing keys scrubbed from worker environment
2. Network egress blocked inside worker sandbox
3. Job execution timeout enforcement
4. Memory and file size limits
"""

import os
import pytest
from medshield import sandbox


def _worker_secret_probe():
    # Attempt to read secrets from inside worker process
    leaked = []
    for k in ("MEDSHIELD_MASTER_KEY", "MEDSHIELD_DB_PASSWORD", "GOOGLE_APPLICATION_CREDENTIALS", "VAULT_TOKEN"):
        if os.environ.get(k):
            leaked.append(k)
    return leaked


def _worker_network_probe():
    # Attempt socket connection from inside worker process
    import socket
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.connect(("1.1.1.1", 80))
    return True


def _worker_timeout_probe():
    import time
    time.sleep(2)
    return "done"


def test_1_worker_secrets_scrubbed(monkeypatch):
    from medshield.config import settings

    monkeypatch.setenv("MEDSHIELD_SANDBOX", "1")
    monkeypatch.setenv("MEDSHIELD_MASTER_KEY", "top_secret_key_123")
    monkeypatch.setenv("MEDSHIELD_DB_PASSWORD", "db_super_secret")
    settings.cache_clear()
    sandbox._reset_pool()

    leaked = sandbox.run(_worker_secret_probe)
    assert leaked == [], f"Worker process should not inherit application secrets! Found: {leaked}"


def test_2_worker_network_denied(monkeypatch):
    from medshield.config import settings

    monkeypatch.setenv("MEDSHIELD_SANDBOX", "1")
    settings.cache_clear()
    sandbox._reset_pool()
    with pytest.raises(Exception) as exc:
        sandbox.run(_worker_network_probe)
    assert "denied" in str(exc.value).lower() or "permission" in str(exc.value).lower() or "unreachable" in str(exc.value).lower() or "errno" in str(exc.value).lower()


def test_3_worker_timeout(monkeypatch):
    from medshield.config import settings

    monkeypatch.setenv("MEDSHIELD_SANDBOX", "1")
    monkeypatch.setenv("MEDSHIELD_JOB_TIMEOUT", "1")
    settings.cache_clear()
    sandbox._reset_pool()
    with pytest.raises(sandbox.SandboxTimeout):
        sandbox.run(_worker_timeout_probe)
    sandbox._reset_pool()
