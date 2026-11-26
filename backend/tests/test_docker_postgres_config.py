"""Offline checks for Docker PostgreSQL configuration; no database is contacted."""
import pytest
from sqlalchemy.engine import make_url
from medshield.config import Settings


def test_docker_database_url_escapes_password(monkeypatch):
    monkeypatch.setenv('MEDSHIELD_DB_PASSWORD', 'synthetic:@/% password')
    monkeypatch.setenv('POSTGRES_DB', 'medshield')
    url = make_url(Settings(database_profile='docker_postgres').db_url)
    assert url.drivername == 'postgresql+psycopg'
    assert url.host == 'postgres' and url.username == 'medshield_app'
    assert url.password == 'synthetic:@/% password'


def test_docker_database_requires_password(monkeypatch):
    monkeypatch.setenv('MEDSHIELD_DB_PASSWORD', '')
    with pytest.raises(ValueError, match='MEDSHIELD_DB_PASSWORD'):
        Settings(database_profile='docker_postgres').db_url
