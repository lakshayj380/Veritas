"""PostgreSQL Row-Level Security, exercised against a real server.

Runs when MEDSHIELD_TEST_PG_ADMIN_URL points at a PostgreSQL instance where we
may create a role and a database (CI provides one as a service container).
The application connects as a NOSUPERUSER / NOBYPASSRLS role, exactly as in
docker-compose, so the database itself enforces tenant isolation.
"""

import os

import pytest
from sqlalchemy import create_engine, select, text
from sqlalchemy.exc import DBAPIError

ADMIN = os.environ.get("MEDSHIELD_TEST_PG_ADMIN_URL")
pytestmark = pytest.mark.skipif(not ADMIN, reason="set MEDSHIELD_TEST_PG_ADMIN_URL to run against PostgreSQL")


@pytest.fixture(scope="module")
def pg_app_url():
    admin = create_engine(ADMIN, isolation_level="AUTOCOMMIT")
    with admin.connect() as c:
        c.execute(text("DROP DATABASE IF EXISTS medshield_rls"))
        exists = c.execute(text("SELECT 1 FROM pg_roles WHERE rolname='medshield_rls_app'")).first()
        if not exists:
            c.execute(text("CREATE ROLE medshield_rls_app LOGIN PASSWORD 'rlspw' NOSUPERUSER NOBYPASSRLS"))
        c.execute(text("CREATE DATABASE medshield_rls"))
    db_admin = create_engine(ADMIN.rsplit("/", 1)[0] + "/medshield_rls", isolation_level="AUTOCOMMIT")
    with db_admin.connect() as c:
        c.execute(text("GRANT USAGE, CREATE ON SCHEMA public TO medshield_rls_app"))
    host = ADMIN.split("@", 1)[1].rsplit("/", 1)[0]
    url = f"postgresql+psycopg://medshield_rls_app:rlspw@{host}/medshield_rls"
    old = os.environ.get("MEDSHIELD_DATABASE_URL")
    os.environ["MEDSHIELD_DATABASE_URL"] = url
    from medshield.config import settings
    from medshield.storage import db

    settings.cache_clear()
    db.reset_engine_for_tests()
    db.init_db()
    yield url
    if old is None:
        os.environ.pop("MEDSHIELD_DATABASE_URL", None)
    else:
        os.environ["MEDSHIELD_DATABASE_URL"] = old
    settings.cache_clear()
    db.reset_engine_for_tests()


def _doc(tenant: str, i: int):
    from medshield.storage.db import Document

    return Document(tenant_id=tenant, owner_id="u", filename_enc=b"x", filename_key=b"k", extension=".txt", kind="text",
                    policy="research", purpose="t", state="RECEIVED", size=i, summary={})


def test_tenant_sees_only_its_rows(pg_app_url):
    from medshield.storage.db import Document, session

    with session("citycare") as s:
        s.add(_doc("citycare", 1))
    with session("sunrise") as s:
        s.add(_doc("sunrise", 2))
    with session("citycare") as s:
        rows = s.execute(select(Document)).scalars().all()  # note: no WHERE tenant_id
        assert rows and all(r.tenant_id == "citycare" for r in rows)
    with session("sunrise") as s:
        assert all(r.tenant_id == "sunrise" for r in s.execute(select(Document)).scalars())


def test_no_tenant_context_sees_nothing(pg_app_url):
    from medshield.storage.db import Document, session

    with session() as s:
        assert s.execute(select(Document)).scalars().all() == []


def test_cannot_write_into_another_tenant(pg_app_url):
    from medshield.storage.db import session

    with pytest.raises(DBAPIError):
        with session("citycare") as s:
            s.add(_doc("sunrise", 3))


def test_cannot_modify_another_tenant_rows(pg_app_url):
    from medshield.storage.db import Document, session

    with session("sunrise") as s:
        d = _doc("sunrise", 99)
        s.add(d)
        s.flush()
        doc_id = d.id

    with session("citycare") as s:
        # Tenant citycare tries to update sunrise doc
        res = s.execute(text("UPDATE documents SET purpose = 'tampered' WHERE id = :id"), {"id": doc_id})
        assert res.rowcount == 0  # RLS filters out rows, 0 rows modified

    with session("sunrise") as s:
        doc = s.get(Document, doc_id)
        assert doc.purpose == "t"  # Preserved


def test_cannot_delete_another_tenant_rows(pg_app_url):
    from medshield.storage.db import Document, session

    with session("sunrise") as s:
        d = _doc("sunrise", 100)
        s.add(d)
        s.flush()
        doc_id = d.id

    with session("citycare") as s:
        res = s.execute(text("DELETE FROM documents WHERE id = :id"), {"id": doc_id})
        assert res.rowcount == 0

    with session("sunrise") as s:
        doc = s.get(Document, doc_id)
        assert doc is not None  # Not deleted


def test_all_tenant_tables_have_force_rls(pg_app_url):
    from medshield.storage.db import TENANT_TABLES

    eng = create_engine(pg_app_url)
    with eng.connect() as c:
        for t in TENANT_TABLES:
            row = c.execute(text("SELECT relrowsecurity, relforcerowsecurity FROM pg_class WHERE relname = :name"), {"name": t}).one()
            assert row[0] is True, f"RLS not enabled on {t}"
            assert row[1] is True, f"FORCE RLS not enabled on {t}"


def test_connection_pool_resets_tenant_context(pg_app_url):
    from medshield.storage.db import Document, session

    with session("citycare") as s:
        pass  # Context was set to citycare

    # Subsequent session with no tenant must not leak citycare context
    with session() as s:
        curr = s.execute(text("SELECT current_setting('app.tenant_id', true)")).scalar()
        assert curr in (None, "")
        assert s.execute(select(Document)).scalars().all() == []


def test_app_role_cannot_bypass(pg_app_url):
    eng = create_engine(pg_app_url)
    with eng.connect() as c:
        row = c.execute(text("SELECT rolsuper, rolbypassrls, rolcreatedb, rolcreaterole FROM pg_roles WHERE rolname = current_user")).one()
        assert row == (False, False, False, False)
        forced = c.execute(text("SELECT relforcerowsecurity FROM pg_class WHERE relname = 'documents'")).scalar()
        assert forced is True
