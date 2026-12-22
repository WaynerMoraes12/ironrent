"""denúncia de avaliação pelo locador

Revision ID: 0014
Revises: 0013
Create Date: 2026-12-22 09:00:00
"""

from alembic import op
import sqlalchemy as sa

from app.db import UTCDateTime


revision = '0014'
down_revision = '0013'
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table('reviews', schema=None) as batch_op:
        batch_op.add_column(sa.Column('reported_at', UTCDateTime(), nullable=True))
        batch_op.add_column(sa.Column('report_reason', sa.String(length=500), nullable=True))
        batch_op.add_column(sa.Column('report_closed_at', UTCDateTime(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table('reviews', schema=None) as batch_op:
        batch_op.drop_column('report_closed_at')
        batch_op.drop_column('report_reason')
        batch_op.drop_column('reported_at')
