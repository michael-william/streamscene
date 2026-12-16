"""Add tv_screens and tv_connections

Revision ID: b7d2e84c1f06
Revises: a1c3f0d97b52
Create Date: 2026-12-16

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = 'b7d2e84c1f06'
down_revision: Union[str, Sequence[str], None] = 'a1c3f0d97b52'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        'tv_screens',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('user_id', postgresql.UUID(as_uuid=True),
                  sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False, unique=True),
        sa.Column('code', sa.String(16), nullable=False, unique=True),
        sa.Column('stream_id', postgresql.UUID(as_uuid=True),
                  sa.ForeignKey('streams.id', ondelete='SET NULL'), nullable=True),
        sa.Column('interval', sa.Integer(), nullable=False),
        sa.Column('post_count', sa.Integer(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        'tv_connections',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('screen_id', postgresql.UUID(as_uuid=True),
                  sa.ForeignKey('tv_screens.id', ondelete='CASCADE'), nullable=False),
        sa.Column('token_hash', sa.String(64), nullable=False, unique=True),
        sa.Column('number', sa.Integer(), nullable=False),
        sa.Column('name', sa.String(50), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('allowed_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('expires_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('last_seen', sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index('ix_tv_connections_screen_id', 'tv_connections', ['screen_id'])


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table('tv_connections')
    op.drop_table('tv_screens')
