"""Preserve identity links while explicitly enabling local credentials."""
from alembic import op
import sqlalchemy as sa

revision = '0004_local_auth_flag'
down_revision = '0003_password_resets'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('users', sa.Column('local_auth_enabled', sa.Boolean(), nullable=False, server_default=sa.true()))
    op.execute('UPDATE users SET local_auth_enabled = FALSE WHERE EXISTS (SELECT 1 FROM firebase_identities WHERE firebase_identities.user_id = users.id)')


def downgrade():
    raise RuntimeError('Automatic downgrade is disabled to protect existing accounts')
