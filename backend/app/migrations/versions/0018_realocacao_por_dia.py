"""realocação registrada dia a dia; frota guardada no cancelamento

Revision ID: 0018
Revises: 0017
Create Date: 2026-12-22 23:30:00
"""

from datetime import date, timedelta

from alembic import op
import sqlalchemy as sa

from app.db import UTCDateTime


revision = '0018'
down_revision = '0017'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        'rebooking_credit_days',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('cancelled_booking_id', sa.Integer(), nullable=False),
        sa.Column('new_booking_id', sa.Integer(), nullable=False),
        sa.Column('day', sa.Date(), nullable=False),
        sa.Column('units', sa.Integer(), nullable=False),
        sa.Column('created_at', UTCDateTime(), nullable=False),
        sa.ForeignKeyConstraint(['cancelled_booking_id'], ['bookings.id']),
        sa.ForeignKeyConstraint(['new_booking_id'], ['bookings.id']),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('cancelled_booking_id', 'new_booking_id', 'day', name='uq_rebooking_credit_day'),
    )
    op.create_index('ix_rebooking_credit_days_cancelled_booking_id', 'rebooking_credit_days', ['cancelled_booking_id'])
    op.create_index('ix_rebooking_credit_days_new_booking_id', 'rebooking_credit_days', ['new_booking_id'])
    # Registros antigos (só o total): espalha pelos dias em comum das duas locações, sem passar do total.
    conn = op.get_bind()
    rows = conn.execute(sa.text(
        "SELECT r.cancelled_booking_id, r.new_booking_id, r.unit_days, r.created_at, c.start_date, c.end_date, c.units, "
        "n.start_date, n.end_date, n.units FROM rebooking_credits r JOIN bookings c ON c.id = r.cancelled_booking_id "
        "JOIN bookings n ON n.id = r.new_booking_id"
    )).all()
    table = sa.table('rebooking_credit_days', sa.column('cancelled_booking_id'), sa.column('new_booking_id'),
                     sa.column('day', sa.Date()), sa.column('units'), sa.column('created_at'))  # valor lido, sem conversão
    out = []
    for cid, nid, left, created, cs, ce, cu, ns, ne, nu in rows:
        cs, ce, ns, ne = (d if isinstance(d, date) else date.fromisoformat(str(d)) for d in (cs, ce, ns, ne))
        day = max(cs, ns)
        while left > 0 and day <= min(ce, ne):
            got = min(left, cu, nu)
            out.append({'cancelled_booking_id': cid, 'new_booking_id': nid, 'day': day, 'units': got, 'created_at': created})
            left -= got
            day += timedelta(days=1)
    if out:
        op.bulk_insert(table, out)
    op.drop_index('ix_rebooking_credits_cancelled_booking_id', table_name='rebooking_credits')
    op.drop_table('rebooking_credits')
    with op.batch_alter_table('bookings', schema=None) as batch_op:
        batch_op.add_column(sa.Column('cancel_fleet_units', sa.Integer(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table('bookings', schema=None) as batch_op:
        batch_op.drop_column('cancel_fleet_units')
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
    op.execute(
        "INSERT INTO rebooking_credits (cancelled_booking_id, new_booking_id, unit_days, created_at) "
        "SELECT cancelled_booking_id, new_booking_id, SUM(units), MIN(created_at) FROM rebooking_credit_days "
        "GROUP BY cancelled_booking_id, new_booking_id"
    )
    op.drop_index('ix_rebooking_credit_days_new_booking_id', table_name='rebooking_credit_days')
    op.drop_index('ix_rebooking_credit_days_cancelled_booking_id', table_name='rebooking_credit_days')
    op.drop_table('rebooking_credit_days')
