"""crédito das fotos

Revision ID: 0010
Revises: 0009
Create Date: 2026-12-20 10:00:00
"""

from alembic import op
import sqlalchemy as sa


revision = '0010'
down_revision = '0009'
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table('equipment_photos', schema=None) as batch_op:
        batch_op.add_column(sa.Column('credit', sa.String(length=300), nullable=True))
        batch_op.add_column(sa.Column('credit_url', sa.String(length=500), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table('equipment_photos', schema=None) as batch_op:
        batch_op.drop_column('credit_url')
        batch_op.drop_column('credit')
