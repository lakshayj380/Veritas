"""Apply the existing reviewed SQL migrations or adopt their marked history.

Existing unversioned schemas fail closed for manual review; no tables are reset.
"""
from pathlib import Path
from alembic import op
from sqlalchemy import inspect, text

revision = '0001_existing_sql'
down_revision = None
branch_labels = None
depends_on = None


def _apply(conn, filename):
    source = (Path(__file__).resolve().parents[2] / 'migrations' / filename).read_text(encoding='utf-8')
    # The existing scripts contain simple DDL, no procedural SQL; let Alembic
    # own the surrounding transaction instead of their BEGIN/COMMIT statements.
    lines = [line for line in source.splitlines()
             if not line.lstrip().startswith('--') and line.strip().upper() not in ('BEGIN;', 'COMMIT;')]
    for statement in '\n'.join(lines).split(';'):
        if statement.strip():
            conn.exec_driver_sql(statement)


def upgrade():
    conn = op.get_bind()
    tables = set(inspect(conn).get_table_names()) - {'alembic_version'}
    if not tables:
        _apply(conn, '001_initial_postgresql.sql')
    elif 'medshield_schema_migrations' not in tables:
        raise RuntimeError('Existing unversioned database requires manual migration review')
    versions = set(conn.execute(text('SELECT version FROM medshield_schema_migrations')).scalars())
    if '001_initial_postgresql' not in versions:
        raise RuntimeError('Existing database is missing the reviewed initial migration marker')
    if '002_user_token_version' not in versions:
        if 'token_version' in {column['name'] for column in inspect(conn).get_columns('users')}:
            raise RuntimeError('Existing token_version column has no migration marker; review required')
        _apply(conn, '002_user_token_version.sql')


def downgrade():
    raise RuntimeError('Automatic downgrade is disabled to protect persisted data')
