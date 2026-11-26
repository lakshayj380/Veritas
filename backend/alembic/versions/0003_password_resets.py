"""Add short-lived, single-use password reset tokens without altering users."""
from alembic import op
import sqlalchemy as sa

revision = '0003_password_resets'
down_revision = '0002_runtime_grants'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table('password_resets',
        sa.Column('id', sa.String(64), primary_key=True),
        sa.Column('tenant_id', sa.String(40), nullable=False),
        sa.Column('user_id', sa.String(32), sa.ForeignKey('users.id'), nullable=False),
        sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('allow_firebase', sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column('used_at', sa.DateTime(timezone=True), nullable=True))
    for column in ('tenant_id', 'user_id', 'expires_at'):
        op.create_index(f'ix_password_resets_{column}', 'password_resets', [column])
    op.execute('ALTER TABLE password_resets ENABLE ROW LEVEL SECURITY')
    op.execute('ALTER TABLE password_resets FORCE ROW LEVEL SECURITY')
    op.execute("CREATE POLICY tenant_isolation ON password_resets USING (tenant_id = current_setting('app.tenant_id', true)) WITH CHECK (tenant_id = current_setting('app.tenant_id', true))")
    op.execute('GRANT SELECT, INSERT, UPDATE, DELETE ON password_resets TO medshield_app')


def downgrade():
    raise RuntimeError('Automatic downgrade is disabled to protect persisted data')
