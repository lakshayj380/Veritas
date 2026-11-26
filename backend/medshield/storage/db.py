"""Relational model (SQLAlchemy 2.0).

No column ever holds patient text. Findings store type, score, location and
review state; values live only inside encrypted objects. Filenames can carry
patient names ("ram_sharma_discharge.pdf"), so they are encrypted as well.

On PostgreSQL every tenant-scoped table has Row-Level Security FORCEd, keyed
on ``app.tenant_id`` which is set per transaction. A forgotten ``WHERE
tenant_id = ...`` in application code still cannot read another tenant's rows.
"""

from __future__ import annotations

import threading
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Iterator

from sqlalchemy import (JSON, Boolean, DateTime, Float, ForeignKey, Integer, LargeBinary, String, UniqueConstraint, create_engine,
                        event, text)
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker

from ..config import settings

_local = threading.local()


def now() -> datetime:
    return datetime.now(timezone.utc)


def new_id() -> str:
    return uuid.uuid4().hex


class Base(DeclarativeBase):
    pass


class Tenant(Base):
    __tablename__ = "tenants"
    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    #: require a second person to approve releases (separation of duties); recommended for teams
    dual_control: Mapped[bool] = mapped_column(Boolean, default=True)
    #: re-confirm password before opening originals or destroying records
    stepup_required: Mapped[bool] = mapped_column(Boolean, default=True)
    samples_job: Mapped[str | None] = mapped_column(String(32), nullable=True)
    samples_loading: Mapped[bool] = mapped_column(Boolean, default=False)
    samples_error: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class User(Base):
    __tablename__ = "users"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    tenant_id: Mapped[str] = mapped_column(ForeignKey("tenants.id"), index=True)
    email: Mapped[str] = mapped_column(String(200), unique=True)
    name: Mapped[str] = mapped_column(String(200))
    role: Mapped[str] = mapped_column(String(40))
    password_hash: Mapped[str] = mapped_column(String(300))
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    local_auth_enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    token_version: Mapped[int] = mapped_column(Integer, default=1)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class FirebaseIdentity(Base):
    __tablename__ = "firebase_identities"
    uid: Mapped[str] = mapped_column(String(256), primary_key=True)  # project ID + Firebase UID
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), unique=True, index=True)


class RevokedSession(Base):
    __tablename__ = "revoked_sessions"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    tenant_id: Mapped[str] = mapped_column(String(40), index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)


class PasswordReset(Base):
    __tablename__ = "password_resets"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)  # SHA-256 of full token
    tenant_id: Mapped[str] = mapped_column(String(40), index=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    allow_firebase: Mapped[bool] = mapped_column(Boolean, default=False)
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Document(Base):
    __tablename__ = "documents"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    tenant_id: Mapped[str] = mapped_column(String(40), index=True)
    owner_id: Mapped[str] = mapped_column(String(32))
    reviewer_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    filename_enc: Mapped[bytes] = mapped_column(LargeBinary)  # sealed original filename
    filename_key: Mapped[bytes] = mapped_column(LargeBinary)
    extension: Mapped[str] = mapped_column(String(12))
    kind: Mapped[str] = mapped_column(String(20))
    policy: Mapped[str] = mapped_column(String(20))
    purpose: Mapped[str] = mapped_column(String(300))
    state: Mapped[str] = mapped_column(String(40), index=True)
    state_reason: Mapped[str] = mapped_column(String(300), default="")
    size: Mapped[int] = mapped_column(Integer)
    honeytoken: Mapped[bool] = mapped_column(Boolean, default=False)
    summary: Mapped[dict] = mapped_column(JSON, default=dict)  # counts by type/route, profile, meta (no values)
    current_version: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)


class StoredObject(Base):
    """Wrapped DEK per stored blob. Deleting the row crypto-shreds the blob."""

    __tablename__ = "object_keys"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    tenant_id: Mapped[str] = mapped_column(String(40), index=True)
    document_id: Mapped[str] = mapped_column(String(32), index=True)
    area: Mapped[str] = mapped_column(String(30))  # originals | analysis | candidates | exports
    wrapped_dek: Mapped[bytes] = mapped_column(LargeBinary)
    key_version: Mapped[int] = mapped_column(Integer)
    sha256: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class Version(Base):
    __tablename__ = "document_versions"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    tenant_id: Mapped[str] = mapped_column(String(40), index=True)
    document_id: Mapped[str] = mapped_column(String(32), index=True)
    number: Mapped[int] = mapped_column(Integer)
    role: Mapped[str] = mapped_column(String(20))  # original | candidate | remediated | export
    parent: Mapped[int | None] = mapped_column(Integer, nullable=True)
    object_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    sha256: Mapped[str] = mapped_column(String(64))
    outcome: Mapped[str | None] = mapped_column(String(40), nullable=True)
    report: Mapped[dict] = mapped_column(JSON, default=dict)
    actions: Mapped[list] = mapped_column(JSON, default=list)
    created_by: Mapped[str] = mapped_column(String(32))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class FindingRow(Base):
    __tablename__ = "findings"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    tenant_id: Mapped[str] = mapped_column(String(40), index=True)
    document_id: Mapped[str] = mapped_column(String(32), index=True)
    key: Mapped[str] = mapped_column(String(80))  # engine finding id, e.g. "body:3", "p1:v0", "manual:2"
    entity_type: Mapped[str] = mapped_column(String(40))
    category: Mapped[str] = mapped_column(String(30))
    score: Mapped[float] = mapped_column(Float)
    route: Mapped[str] = mapped_column(String(10))
    review: Mapped[str] = mapped_column(String(15))
    segment: Mapped[str] = mapped_column(String(200))
    start: Mapped[int] = mapped_column(Integer)
    end: Mapped[int] = mapped_column(Integer)
    bbox: Mapped[list] = mapped_column(JSON, default=list)
    sources: Mapped[list] = mapped_column(JSON, default=list)
    reasons: Mapped[list] = mapped_column(JSON, default=list)
    manual: Mapped[bool] = mapped_column(Boolean, default=False)
    decided_by: Mapped[str | None] = mapped_column(String(32), nullable=True)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Approval(Base):
    __tablename__ = "approvals"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    tenant_id: Mapped[str] = mapped_column(String(40), index=True)
    document_id: Mapped[str] = mapped_column(String(32), index=True)
    version: Mapped[int] = mapped_column(Integer)
    sha256: Mapped[str] = mapped_column(String(64))
    approver_id: Mapped[str] = mapped_column(String(32))
    note: Mapped[str] = mapped_column(String(500), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class Export(Base):
    __tablename__ = "exports"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    tenant_id: Mapped[str] = mapped_column(String(40), index=True)
    document_id: Mapped[str] = mapped_column(String(32), index=True)
    version: Mapped[int] = mapped_column(Integer)
    object_id: Mapped[str] = mapped_column(String(32))
    sha256: Mapped[str] = mapped_column(String(64))
    recipient: Mapped[str] = mapped_column(String(200))
    purpose: Mapped[str] = mapped_column(String(300))
    fingerprint_tokens: Mapped[list] = mapped_column(JSON, default=list)  # fake tokens only: used for leak tracing
    created_by: Mapped[str] = mapped_column(String(32))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    downloads: Mapped[int] = mapped_column(Integer, default=0)


class AuditEvent(Base):
    __tablename__ = "audit_events"
    __table_args__ = (UniqueConstraint("tenant_id", "seq", name="uq_audit_tenant_seq"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    tenant_id: Mapped[str] = mapped_column(String(40), index=True)
    seq: Mapped[int | None] = mapped_column(Integer, nullable=True)  # assigned when sealed into the chain
    ts: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    actor_id: Mapped[str] = mapped_column(String(32))
    actor_role: Mapped[str] = mapped_column(String(40))
    action: Mapped[str] = mapped_column(String(60), index=True)
    target: Mapped[str] = mapped_column(String(80))
    outcome: Mapped[str] = mapped_column(String(20))
    details: Mapped[dict] = mapped_column(JSON, default=dict)
    prev_hash: Mapped[str] = mapped_column(String(64))
    hash: Mapped[str] = mapped_column(String(64))


class Alert(Base):
    __tablename__ = "security_alerts"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    tenant_id: Mapped[str] = mapped_column(String(40), index=True)
    ts: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    severity: Mapped[str] = mapped_column(String(10))
    rule: Mapped[str] = mapped_column(String(60))
    actor_id: Mapped[str] = mapped_column(String(32))
    target: Mapped[str] = mapped_column(String(80))
    details: Mapped[dict] = mapped_column(JSON, default=dict)
    acknowledged_by: Mapped[str | None] = mapped_column(String(32), nullable=True)


TENANT_TABLES = ["documents", "object_keys", "document_versions", "findings", "approvals", "exports", "audit_events",
                 "security_alerts", "revoked_sessions", "password_resets"]

_engine = None
_Session: sessionmaker | None = None


def engine():
    global _engine, _Session
    if _engine is None:
        url = settings().db_url
        kwargs = {"pool_pre_ping": True}
        if url.startswith("sqlite"):
            kwargs["connect_args"] = {"check_same_thread": False, "timeout": 30.0}
        elif settings().database_profile == "neon_dev":
            import certifi

            kwargs.update(pool_size=5, max_overflow=5,
                          connect_args={"connect_timeout": 10, "sslrootcert": certifi.where()})
        _engine = create_engine(url, **kwargs)
        if url.startswith("sqlite"):
            @event.listens_for(_engine, "connect")
            def _pragmas(dbapi_conn, _):  # noqa: ANN001
                cur = dbapi_conn.cursor()
                cur.execute("PRAGMA journal_mode=WAL")
                cur.execute("PRAGMA busy_timeout=30000")
                cur.execute("PRAGMA foreign_keys=ON")
                cur.close()
        _Session = sessionmaker(_engine, expire_on_commit=False)
    return _engine


#: columns added after the first release: (table, column, DDL type + default)
_ADDED_COLUMNS = [("tenants", "dual_control", "BOOLEAN NOT NULL DEFAULT TRUE"),
                  ("tenants", "stepup_required", "BOOLEAN NOT NULL DEFAULT TRUE"),
                  ("tenants", "samples_job", "VARCHAR(32)"),
                  ("tenants", "samples_loading", "BOOLEAN NOT NULL DEFAULT FALSE"),
                  ("tenants", "samples_error", "BOOLEAN NOT NULL DEFAULT FALSE"),
                  ("users", "token_version", "INTEGER NOT NULL DEFAULT 1"),
                  ("users", "local_auth_enabled", "BOOLEAN NOT NULL DEFAULT FALSE")]


def _ensure_columns(eng) -> None:
    """Minimal forward-only migration for columns added after a database was created."""
    from sqlalchemy import inspect

    insp = inspect(eng)
    with eng.begin() as conn:
        for table, column, ddl in _ADDED_COLUMNS:
            if table in insp.get_table_names() and column not in {c["name"] for c in insp.get_columns(table)}:
                conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {column} {ddl}"))
                if table == 'users' and column == 'local_auth_enabled':
                    conn.execute(text('UPDATE users SET local_auth_enabled = TRUE WHERE NOT EXISTS '
                                      '(SELECT 1 FROM firebase_identities WHERE firebase_identities.user_id = users.id)'))


def init_db() -> None:
    eng = engine()
    if settings().database_profile in ("neon_dev", "docker_postgres"):
        # Remote schemas must be provisioned and reviewed separately. Never run
        # the legacy startup DDL or replace existing policies on a Neon target.
        from sqlalchemy import inspect

        missing = set(Base.metadata.tables) - set(inspect(eng).get_table_names())
        if missing:
            raise RuntimeError("Neon schema is incomplete; provision and verify it separately before startup")
        with eng.connect() as conn:
            bypass = conn.execute(text("SELECT rolsuper OR rolbypassrls FROM pg_roles WHERE rolname = current_user")).scalar_one()
            if bypass:
                raise RuntimeError("Neon runtime role must not bypass row-level security")
            if not inspect(conn).has_table("medshield_schema_migrations"):
                raise RuntimeError("Neon migration history is missing")
            revision = conn.execute(text("SELECT version FROM medshield_schema_migrations WHERE version = '001_initial_postgresql'")).scalar_one_or_none()
            if revision is None:
                raise RuntimeError("Neon migration revision is missing")
            revision = conn.execute(text("SELECT version FROM medshield_schema_migrations WHERE version = '002_user_token_version'")).scalar_one_or_none()
            if revision is None or "token_version" not in {column["name"] for column in inspect(conn).get_columns("users")}:
                raise RuntimeError("Neon user token-version migration is missing")
            if conn.execute(text("SELECT has_schema_privilege(current_user, current_schema(), 'CREATE')")).scalar_one():
                raise RuntimeError("Neon runtime role must not have schema CREATE permission")
            rows = conn.execute(text("""
                SELECT c.relname, c.relrowsecurity, c.relforcerowsecurity,
                       pg_has_role(current_user, c.relowner, 'USAGE') AS owns_table,
                       p.polpermissive, p.polcmd, p.polroles = ARRAY[0::oid] AS public_policy,
                       (SELECT count(*) FROM pg_policy all_p WHERE all_p.polrelid = c.oid) AS policy_count,
                       pg_get_expr(p.polqual, p.polrelid) AS using_expr,
                       pg_get_expr(p.polwithcheck, p.polrelid) AS check_expr
                FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
                LEFT JOIN pg_policy p ON p.polrelid = c.oid AND p.polname = 'tenant_isolation'
                WHERE n.nspname = current_schema() AND c.relname = ANY(:tables)
                  AND c.relkind IN ('r', 'p')
            """), {"tables": TENANT_TABLES}).mappings().all()
            def normalize(expr):
                return "".join((expr or "").replace("::text", "").split()).replace("(", "").replace(")", "")

            expected = normalize("tenant_id = current_setting('app.tenant_id', true)")
            if len(rows) != len(TENANT_TABLES) or any(
                not row["relrowsecurity"] or not row["relforcerowsecurity"] or row["owns_table"]
                or row["policy_count"] != 1 or not row["polpermissive"] or row["polcmd"] != "*" or not row["public_policy"]
                or normalize(row["using_expr"]) != expected or normalize(row["check_expr"]) != expected
                for row in rows
            ):
                raise RuntimeError("Neon tenant RLS policies or ownership are unsafe")
        return
    Base.metadata.create_all(eng)
    _ensure_columns(eng)
    if settings().is_postgres:
        with eng.begin() as conn:
            for t in TENANT_TABLES:
                conn.execute(text(f"ALTER TABLE {t} ENABLE ROW LEVEL SECURITY"))
                conn.execute(text(f"ALTER TABLE {t} FORCE ROW LEVEL SECURITY"))
                conn.execute(text(f"DROP POLICY IF EXISTS tenant_isolation ON {t}"))
                conn.execute(text(
                    f"CREATE POLICY tenant_isolation ON {t} USING (tenant_id = current_setting('app.tenant_id', true)) "
                    f"WITH CHECK (tenant_id = current_setting('app.tenant_id', true))"))


@contextmanager
def session(tenant_id: str | None = None, seal_audit: bool = True, *, write_lock: bool = False) -> Iterator[Session]:
    engine()
    assert _Session is not None

    # Re-entrant session check on current thread
    active_s = getattr(_local, "session", None)
    if active_s is not None:
        active_tenant = getattr(_local, "tenant_id", None)
        if tenant_id and active_tenant and tenant_id != active_tenant:
            raise ValueError(f"Cross-tenant session nesting violation: active={active_tenant}, requested={tenant_id}")
        if write_lock and not getattr(_local, "write_locked", False):
            if not settings().is_postgres:
                try:
                    active_s.execute(text("BEGIN IMMEDIATE"))
                except Exception:
                    pass
            _local.write_locked = True
        _local.depth += 1
        try:
            yield active_s
        except Exception:
            _local.failed = True
            raise
        finally:
            _local.depth -= 1
        return

    # Outer-most session owner
    s = _Session()
    _local.session = s
    _local.tenant_id = tenant_id
    _local.depth = 1
    _local.write_locked = write_lock
    _local.failed = False
    try:
        # Acquire before reading: a deleted record must never be recreated by a
        # worker that read it before deletion. These locks also work across API
        # processes (unlike a Python threading.Lock).
        if write_lock and not settings().is_postgres:
            s.execute(text("BEGIN IMMEDIATE"))
        if tenant_id and settings().is_postgres:
            s.execute(text("SELECT set_config('app.tenant_id', :t, true)"), {"t": tenant_id})
            if write_lock:
                s.execute(text("SELECT id FROM tenants WHERE id = :t FOR UPDATE"), {"t": tenant_id})
        yield s
        if getattr(_local, "failed", False):
            s.rollback()
        else:
            s.commit()
    except Exception:
        s.rollback()
        raise
    finally:
        _local.session = None
        _local.tenant_id = None
        _local.depth = 0
        _local.write_locked = False
        _local.failed = False
        tenants = s.info.pop("audit_tenants", set())
        s.close()
    if seal_audit and tenants:
        from ..security.audit import seal  # chain the events this transaction recorded

        for t in tenants:
            seal(t)


def reset_engine_for_tests() -> None:
    global _engine, _Session
    if _engine is not None:
        _engine.dispose()
    _engine = None
    _Session = None
