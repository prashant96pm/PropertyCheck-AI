"""facts read from official copies

Revision ID: e2a4c6b8d0f1
Revises: d7f3b1a9c5e2
Create Date: 2026-12-19 17:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = 'e2a4c6b8d0f1'
down_revision: Union[str, None] = 'd7f3b1a9c5e2'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('official_copies', sa.Column('facts', postgresql.JSONB(astext_type=sa.Text()), nullable=True))
    op.add_column('official_copies', sa.Column('facts_status', sa.String(length=20), nullable=True))


def downgrade() -> None:
    op.drop_column('official_copies', 'facts_status')
    op.drop_column('official_copies', 'facts')
