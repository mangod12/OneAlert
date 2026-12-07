"""Add session_version, failed_login_count and locked_until to users.

Revision ID: b8c1d3e5f702
Revises: a7d92e4c610f
Create Date: 2026-12-08 03:00:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = 'b8c1d3e5f702'
down_revision: Union[str, None] = 'a7d92e4c610f'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _columns() -> set[str]:
    inspector = sa.inspect(op.get_bind())
    if 'users' not in inspector.get_table_names():
        return set()
    return {c['name'] for c in inspector.get_columns('users')}


def upgrade() -> None:
    # Additive and guarded: some installs created users via metadata create_all.
    existing = _columns()
    if not existing:
        return
    if 'session_version' not in existing:
        op.add_column('users', sa.Column('session_version', sa.Integer(), nullable=False, server_default='0'))
    if 'failed_login_count' not in existing:
        op.add_column('users', sa.Column('failed_login_count', sa.Integer(), nullable=False, server_default='0'))
    if 'locked_until' not in existing:
        op.add_column('users', sa.Column('locked_until', sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    existing = _columns()
    for name in ('locked_until', 'failed_login_count', 'session_version'):
        if name in existing:
            op.drop_column('users', name)
