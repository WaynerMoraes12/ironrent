"""política de cancelamento, horímetro e prorrogação

Revision ID: 0015
Revises: 0014
Create Date: 2026-12-22 15:00:00
"""

from alembic import op
import sqlalchemy as sa

from app.db import UTCDateTime


revision = '0015'
down_revision = '0014'
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table('equipments', schema=None) as batch_op:
        batch_op.add_column(sa.Column('hours_per_day', sa.Integer(), nullable=False, server_default='8'))
        batch_op.add_column(sa.Column('extra_hour_cents', sa.BigInteger(), nullable=True))

    with op.batch_alter_table('bookings', schema=None) as batch_op:
        batch_op.add_column(sa.Column('cancel_fee_cents', sa.BigInteger(), nullable=False, server_default='0'))
        batch_op.add_column(sa.Column('cancel_fee_refunded_cents', sa.BigInteger(), nullable=False, server_default='0'))
        batch_op.add_column(sa.Column('cancel_fee_until', UTCDateTime(), nullable=True))
        batch_op.add_column(sa.Column('hours_per_day', sa.Integer(), nullable=False, server_default='8'))
        batch_op.add_column(sa.Column('extra_hour_cents', sa.BigInteger(), nullable=False, server_default='0'))
        batch_op.add_column(sa.Column('meter_start_tenths', sa.BigInteger(), nullable=True))
        batch_op.add_column(sa.Column('meter_end_tenths', sa.BigInteger(), nullable=True))
        batch_op.add_column(sa.Column('extra_hours_tenths', sa.BigInteger(), nullable=False, server_default='0'))
        batch_op.add_column(sa.Column('extra_hours_cents', sa.BigInteger(), nullable=False, server_default='0'))
        batch_op.add_column(sa.Column('extended_days', sa.Integer(), nullable=False, server_default='0'))

    with op.batch_alter_table('charge_requests', schema=None) as batch_op:
        batch_op.add_column(sa.Column('extend_to', sa.Date(), nullable=True))
        batch_op.add_column(sa.Column('expires_at', UTCDateTime(), nullable=True))
        batch_op.add_column(sa.Column('refunded_cents', sa.BigInteger(), nullable=False, server_default='0'))


def downgrade() -> None:
    with op.batch_alter_table('charge_requests', schema=None) as batch_op:
        batch_op.drop_column('refunded_cents')
        batch_op.drop_column('expires_at')
        batch_op.drop_column('extend_to')

    with op.batch_alter_table('bookings', schema=None) as batch_op:
        for col in ('extended_days', 'extra_hours_cents', 'extra_hours_tenths', 'meter_end_tenths', 'meter_start_tenths',
                    'extra_hour_cents', 'hours_per_day', 'cancel_fee_until', 'cancel_fee_refunded_cents', 'cancel_fee_cents'):
            batch_op.drop_column(col)

    with op.batch_alter_table('equipments', schema=None) as batch_op:
        batch_op.drop_column('extra_hour_cents')
        batch_op.drop_column('hours_per_day')
