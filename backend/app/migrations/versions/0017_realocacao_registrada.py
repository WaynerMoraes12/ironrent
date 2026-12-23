"""realocação registrada no pagamento da locação nova

Revision ID: 0017
Revises: 0016
Create Date: 2026-12-22 22:00:00
"""

from alembic import op
import sqlalchemy as sa

from app.db import UTCDateTime


revision = '0017'
down_revision = '0016'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        'rebooking_credits',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('cancelled_booking_id', sa.Integer(), nullable=False),
        sa.Column('new_booking_id', sa.Integer(), nullable=False),
        sa.Column('unit_days', sa.Integer(), nullable=False),
        sa.Column('created_at', UTCDateTime(), nullable=False),
        sa.ForeignKeyConstraint(['cancelled_booking_id'], ['bookings.id']),
        sa.ForeignKeyConstraint(['new_booking_id'], ['bookings.id']),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('cancelled_booking_id', 'new_booking_id', name='uq_rebooking_credit'),
    )
    op.create_index('ix_rebooking_credits_cancelled_booking_id', 'rebooking_credits', ['cancelled_booking_id'])
    with op.batch_alter_table('bookings', schema=None) as batch_op:
        batch_op.drop_column('cancel_fleet_units')


def downgrade() -> None:
    with op.batch_alter_table('bookings', schema=None) as batch_op:
        batch_op.add_column(sa.Column('cancel_fleet_units', sa.Integer(), nullable=True))
    op.drop_index('ix_rebooking_credits_cancelled_booking_id', table_name='rebooking_credits')
    op.drop_table('rebooking_credits')
