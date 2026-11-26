"""Phase 5 SQLite Transaction Safety & Re-entrancy Tests (REM-05).

Test matrix:
1. Nested read transactions
2. Nested write transactions (write inside write)
3. Read inside write
4. Write inside read
5. Nested exception triggers outer rollback
6. Outer transaction rollback discards inner writes
7. Concurrent user threads
8. Cross-tenant session nesting violation detection
9. Export creation safety
10. Audit creation safety
"""

import threading
import pytest
from sqlalchemy import select

from medshield.storage.db import init_db, session, Tenant, User, AuditEvent
from medshield.seed import seed_accounts


@pytest.fixture(autouse=True)
def setup_db():
    init_db()
    seed_accounts()


def test_1_nested_read_transactions():
    with session("citycare") as s1:
        t1 = s1.get(Tenant, "citycare")
        assert t1 is not None
        with session("citycare") as s2:
            assert s1 is s2  # Same session instance reused
            t2 = s2.get(Tenant, "citycare")
            assert t2.name == t1.name


def test_2_nested_write_transactions():
    with session("citycare", write_lock=True) as s1:
        with session("citycare", write_lock=True) as s2:
            assert s1 is s2
            # Perform query without database locked error
            u = s2.execute(select(User).where(User.tenant_id == "citycare")).scalars().first()
            assert u is not None


def test_3_read_inside_write():
    with session("citycare", write_lock=True) as s1:
        with session("citycare", write_lock=False) as s2:
            assert s1 is s2
            u = s2.execute(select(User).where(User.tenant_id == "citycare")).scalars().first()
            assert u is not None


def test_4_write_inside_read():
    with session("citycare", write_lock=False) as s1:
        with session("citycare", write_lock=True) as s2:
            assert s1 is s2
            u = s2.execute(select(User).where(User.tenant_id == "citycare")).scalars().first()
            assert u is not None


def test_5_and_6_nested_exception_triggers_outer_rollback():
    # Attempt inserting a tenant in an inner block that subsequently raises
    test_tid = "temp-rollback-test"
    try:
        with session("citycare", write_lock=True) as s1:
            s1.add(Tenant(id=test_tid, name="Rollback Test Hospital", dual_control=False, stepup_required=False))
            with session("citycare", write_lock=True) as s2:
                # Deliberate exception in nested block
                raise RuntimeError("Simulated failure in inner transaction")
    except RuntimeError:
        pass

    # Verify that the insert was completely rolled back
    with session() as s_check:
        t = s_check.get(Tenant, test_tid)
        assert t is None, "Tenant record should have been rolled back!"


def test_7_concurrent_threads():
    errors = []

    def worker(worker_id):
        try:
            with session("citycare", write_lock=True) as s:
                u = s.execute(select(User).where(User.tenant_id == "citycare")).scalars().first()
                assert u is not None
        except Exception as e:
            errors.append(e)

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(5)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert len(errors) == 0, f"Concurrent thread errors: {errors}"


def test_8_cross_tenant_nesting_detection():
    # Attempting to nest Tenant B inside Tenant A must raise ValueError to prevent context leakage!
    with pytest.raises(ValueError) as exc:
        with session("tenant_alpha", write_lock=True) as s1:
            with session("tenant_beta", write_lock=True) as s2:
                pass
    assert "Cross-tenant session nesting violation" in str(exc.value)


def test_9_audit_creation_nested_safety():
    from medshield.security import audit

    with session("citycare", write_lock=True) as s1:
        # Calling audit.record() inside a session
        audit.record(s1, "citycare", "system", "system", "test.event", "target123")
        ev = s1.execute(select(AuditEvent).where(AuditEvent.action == "test.event")).scalars().first()
        assert ev is not None
