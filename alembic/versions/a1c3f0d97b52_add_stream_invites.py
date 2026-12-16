"""Add stream_invites

Revision ID: a1c3f0d97b52
Revises: 531e06c33d61
Create Date: 2026-12-16

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = 'a1c3f0d97b52'
down_revision: Union[str, Sequence[str], None] = '531e06c33d61'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        'stream_invites',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('stream_id', postgresql.UUID(as_uuid=True),
                  sa.ForeignKey('streams.id', ondelete='CASCADE'), nullable=False),
        sa.Column('user_id', postgresql.UUID(as_uuid=True),
                  sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('revoked_at', sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index('ix_stream_invites_stream_id', 'stream_invites', ['stream_id'])
    op.create_index('ix_stream_invites_user_id', 'stream_invites', ['user_id'])


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table('stream_invites')
