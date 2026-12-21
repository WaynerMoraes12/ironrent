"""mensagens da locação

Revision ID: 0012
Revises: 0011
Create Date: 2026-12-21 14:00:00
"""

from alembic import op
import sqlalchemy as sa

from app.db import UTCDateTime


revision = '0012'
down_revision = '0011'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        'booking_messages',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('booking_id', sa.Integer(), nullable=False),
        sa.Column('sender_id', sa.Integer(), nullable=False),
        sa.Column('body', sa.Text(), nullable=False),
        sa.Column('masked', sa.Boolean(), nullable=False),
        sa.Column('read_at', UTCDateTime(), nullable=True),
        sa.Column('created_at', UTCDateTime(), nullable=False),
        sa.ForeignKeyConstraint(['booking_id'], ['bookings.id']),
        sa.ForeignKeyConstraint(['sender_id'], ['users.id']),
        sa.PrimaryKeyConstraint('id'),
    )
    with op.batch_alter_table('booking_messages', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_booking_messages_booking_id'), ['booking_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_booking_messages_sender_id'), ['sender_id'], unique=False)


def downgrade() -> None:
    op.drop_table('booking_messages')
