"""Run reviewed migrations using the separately supplied administrator role."""
import os

from alembic import context
from sqlalchemy import create_engine, pool
from sqlalchemy.engine import URL


def run_migrations_online():
    password = os.environ.get('POSTGRES_PASSWORD', '')
    if not password:
        raise RuntimeError('POSTGRES_PASSWORD is required for migrations')
    url = URL.create('postgresql+psycopg', username=os.environ.get('POSTGRES_USER', 'postgres'),
                     password=password, host='postgres', port=5432,
                     database=os.environ.get('POSTGRES_DB', 'medshield'))
    engine = create_engine(url, poolclass=pool.NullPool)
    with engine.connect() as connection:
        context.configure(connection=connection, target_metadata=None)
        with context.begin_transaction():
            context.run_migrations()
    engine.dispose()


if context.is_offline_mode():
    raise RuntimeError('Offline SQL generation is not supported for the legacy migration bridge')
run_migrations_online()
