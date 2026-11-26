"""Grant runtime access while keeping schema ownership with the migration role."""
from alembic import op

revision = '0002_runtime_grants'
down_revision = '0001_existing_sql'
branch_labels = None
depends_on = None


def upgrade():
    op.execute('REVOKE CREATE ON SCHEMA public FROM PUBLIC')
    op.execute('REVOKE CREATE ON SCHEMA public FROM medshield_app')
    op.execute('GRANT USAGE ON SCHEMA public TO medshield_app')
    op.execute('GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO medshield_app')
    op.execute('REVOKE INSERT, UPDATE, DELETE ON medshield_schema_migrations, alembic_version FROM medshield_app')
    op.execute('GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO medshield_app')
    op.execute('ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO medshield_app')
    op.execute('ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT USAGE, SELECT ON SEQUENCES TO medshield_app')


def downgrade():
    raise RuntimeError('Automatic downgrade is disabled to protect persisted data')
