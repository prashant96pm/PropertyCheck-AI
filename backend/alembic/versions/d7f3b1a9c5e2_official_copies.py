"""official copies of land records (Landeed)

Revision ID: d7f3b1a9c5e2
Revises: c41e7a9d2b10
Create Date: 2026-12-19 12:30:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = 'd7f3b1a9c5e2'
down_revision: Union[str, None] = 'c41e7a9d2b10'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'official_copies',
        sa.Column('id', sa.String(length=40), nullable=False),
        sa.Column('user_id', sa.String(length=40), nullable=True),
        sa.Column('property_id', sa.String(length=40), nullable=False),
        sa.Column('provider', sa.String(length=20), nullable=False),
        sa.Column('product', sa.String(length=80), nullable=False),
        sa.Column('kind', sa.String(length=20), nullable=False),
        sa.Column('address_id', sa.BigInteger(), nullable=True),
        sa.Column('address_display', sa.String(length=300), nullable=True),
        sa.Column('fields', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column('search_log_uuid', sa.String(length=64), nullable=False),
        sa.Column('status', sa.String(length=20), nullable=False),
        sa.Column('outcome', sa.String(length=40), nullable=True),
        sa.Column('failure', sa.Text(), nullable=True),
        sa.Column('price_paise', sa.Integer(), nullable=False),
        sa.Column('charged_paise', sa.Integer(), nullable=False),
        sa.Column('document_id', sa.String(length=40), nullable=True),
        sa.Column('is_mock', sa.Boolean(), nullable=False),
        sa.Column('attempts', sa.Integer(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('settled_at', sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['property_id'], ['properties.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['document_id'], ['documents.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('search_log_uuid'),
    )
    op.create_index('ix_official_copies_user_id', 'official_copies', ['user_id'])
    op.create_index('ix_official_copies_property_id', 'official_copies', ['property_id'])
    op.create_index('ix_official_copies_created_at', 'official_copies', ['created_at'])


def downgrade() -> None:
    op.drop_index('ix_official_copies_created_at', table_name='official_copies')
    op.drop_index('ix_official_copies_property_id', table_name='official_copies')
    op.drop_index('ix_official_copies_user_id', table_name='official_copies')
    op.drop_table('official_copies')
