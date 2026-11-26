"""Explicitly enabled synthetic tests for the designated Neon development branch."""

import os
import uuid

import pytest
from sqlalchemy import select, text, update, delete
from sqlalchemy.exc import DBAPIError

pytestmark = pytest.mark.skipif(os.environ.get("MEDSHIELD_RUN_NEON_TESTS") != "1", reason="explicit Neon development test opt-in required")


def test_neon_schema_and_synthetic_persistence():
    from medshield.config import settings
    from medshield.storage.db import Base, Document, engine, init_db, session
    from sqlalchemy import inspect

    assert settings().database_profile == "neon_dev"
    assert engine().url.host == "ep-lucky-wind-bdzthr3n-pooler.c-8.us-east-2.aws.neon.tech"
    init_db()
    assert set(Base.metadata.tables).issubset(inspect(engine()).get_table_names())
    tenant_a = "synthetic-a-" + uuid.uuid4().hex[:20]
    tenant_b = "synthetic-b-" + uuid.uuid4().hex[:20]
    doc_id = uuid.uuid4().hex
    rolled_back_id = uuid.uuid4().hex

    def document(doc_id, tenant):
        return Document(id=doc_id, tenant_id=tenant, owner_id="synthetic", filename_enc=b"synthetic",
                        filename_key=b"synthetic", extension=".txt", kind="text", policy="research",
                        purpose="synthetic test", state="RECEIVED", size=1, summary={})

    try:
        with session(tenant_a) as s:
            s.add(document(doc_id, tenant_a))
        with session(tenant_a) as s:
            assert s.get(Document, doc_id).state == "RECEIVED"
        with session(tenant_a) as s:
            s.get(Document, doc_id).state = "REVIEW"
        with session(tenant_a) as s:
            assert s.get(Document, doc_id).state == "REVIEW"
        with session(tenant_b) as s:
            assert s.get(Document, doc_id) is None
            assert s.execute(update(Document).where(Document.id == doc_id).values(state="DENIED")).rowcount == 0
            assert s.execute(delete(Document).where(Document.id == doc_id)).rowcount == 0
        with session() as s:
            assert s.get(Document, doc_id) is None
        with pytest.raises(DBAPIError):
            with session(tenant_a) as s:
                s.add(document(uuid.uuid4().hex, tenant_b))
        with pytest.raises(ValueError):
            with session(tenant_a) as s:
                s.add(document(rolled_back_id, tenant_a))
                s.flush()
                raise ValueError("deliberate rollback")
        with session(tenant_a) as s:
            assert s.get(Document, rolled_back_id) is None
            assert s.get(Document, doc_id).state == "REVIEW"
        # Reuse the same pool with alternating tenant contexts.
        for tenant, expected in ((tenant_b, False), (tenant_a, True), (tenant_b, False)):
            with session(tenant) as s:
                assert (s.execute(select(Document).where(Document.id == doc_id)).scalar_one_or_none() is not None) == expected
    finally:
        with session(tenant_a, seal_audit=False) as s:
            s.execute(delete(Document).where(Document.id.in_([doc_id, rolled_back_id])))
