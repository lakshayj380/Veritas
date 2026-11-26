"""Offline checks for the opt-in Neon configuration; no database is contacted."""

import pytest

from medshield.config import Settings


def test_neon_normalizes_driver_and_preserves_security():
    s = Settings(database_profile="neon_dev", database_url=(
        "postgresql://example:secret@example.invalid/db?sslmode=verify-full&channel_binding=require"))
    assert s.db_url.startswith("postgresql+psycopg://")
    assert "channel_binding=require" in s.db_url
    assert "secret" not in repr(s)


@pytest.mark.parametrize("url", [
    "", "sqlite:///test.db", "postgresql://example.invalid/db?sslmode=require&channel_binding=require",
    "postgresql://example.invalid/db?sslmode=verify-full", "not a url",
])
def test_neon_rejects_missing_or_insecure_configuration(url):
    with pytest.raises(ValueError):
        Settings(database_profile="neon_dev", database_url=url).db_url


def test_default_keeps_local_sqlite(tmp_path):
    assert Settings(data_dir=tmp_path, database_profile="local_offline", database_url="").db_url.startswith("sqlite:///")


def test_neon_initialization_does_not_run_schema_ddl(monkeypatch):
    from medshield.storage import db

    class Inspector:
        def get_table_names(self):
            return []

    monkeypatch.setattr(db, "engine", lambda: object())
    monkeypatch.setattr(db, "settings", lambda: Settings(database_profile="neon_dev"))
    monkeypatch.setattr("sqlalchemy.inspect", lambda engine: Inspector())
    with pytest.raises(RuntimeError, match="schema is incomplete"):
        db.init_db()


def test_neon_initialization_rejects_rls_bypass(monkeypatch):
    from medshield.storage import db

    class Result:
        def scalar_one(self):
            return True

    class Connection:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def execute(self, query):
            return Result()

    class Engine:
        def connect(self):
            return Connection()

    class Inspector:
        def get_table_names(self):
            return list(db.Base.metadata.tables)

    monkeypatch.setattr(db, "engine", Engine)
    monkeypatch.setattr(db, "settings", lambda: Settings(database_profile="neon_dev"))
    monkeypatch.setattr("sqlalchemy.inspect", lambda engine: Inspector())
    with pytest.raises(RuntimeError, match="must not bypass"):
        db.init_db()


def test_neon_initialization_rejects_missing_rls(monkeypatch):
    from medshield.storage import db

    class Result:
        def __init__(self, value):
            self.value = value

        def scalar_one(self):
            return self.value

        def scalar_one_or_none(self):
            return self.value

        def mappings(self):
            return self

        def all(self):
            return []

    class Connection:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def execute(self, query, *args):
            sql = str(query)
            if "rolsuper" in sql or "has_schema_privilege" in sql:
                return Result(False)
            if "SELECT version" in sql:
                return Result("001_initial_postgresql")
            return Result(None)

    class Engine:
        def connect(self):
            return Connection()

    class Inspector:
        def get_table_names(self):
            return list(db.Base.metadata.tables)

        def has_table(self, name):
            return True

        def get_columns(self, name):
            return [{"name": "token_version"}]

    monkeypatch.setattr(db, "engine", Engine)
    monkeypatch.setattr(db, "settings", lambda: Settings(database_profile="neon_dev"))
    monkeypatch.setattr("sqlalchemy.inspect", lambda engine: Inspector())
    with pytest.raises(RuntimeError, match="RLS policies"):
        db.init_db()
