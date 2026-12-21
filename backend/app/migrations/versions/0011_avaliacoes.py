"""avaliações das locações

Revision ID: 0011
Revises: 0010
Create Date: 2026-12-21 10:00:00
"""

from alembic import op
import sqlalchemy as sa

from app.db import UTCDateTime


revision = '0011'
down_revision = '0010'
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table('equipments', schema=None) as batch_op:
        batch_op.add_column(sa.Column('rating_sum', sa.Integer(), server_default='0', nullable=False))
        batch_op.add_column(sa.Column('rating_count', sa.Integer(), server_default='0', nullable=False))
    op.create_table(
        'reviews',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('booking_id', sa.Integer(), nullable=False),
        sa.Column('equipment_id', sa.Integer(), nullable=False),
        sa.Column('owner_id', sa.Integer(), nullable=False),
        sa.Column('author_id', sa.Integer(), nullable=False),
        sa.Column('rating', sa.Integer(), nullable=False),
        sa.Column('comment', sa.Text(), nullable=False),
        sa.Column('owner_reply', sa.Text(), nullable=True),
        sa.Column('owner_reply_at', UTCDateTime(), nullable=True),
        sa.Column('hidden_at', UTCDateTime(), nullable=True),
        sa.Column('hidden_reason', sa.String(length=500), nullable=True),
        sa.Column('created_at', UTCDateTime(), nullable=False),
        sa.ForeignKeyConstraint(['author_id'], ['users.id']),
        sa.ForeignKeyConstraint(['booking_id'], ['bookings.id']),
        sa.ForeignKeyConstraint(['equipment_id'], ['equipments.id']),
        sa.ForeignKeyConstraint(['owner_id'], ['users.id']),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('booking_id'),
    )
    with op.batch_alter_table('reviews', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_reviews_author_id'), ['author_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_reviews_equipment_id'), ['equipment_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_reviews_owner_id'), ['owner_id'], unique=False)


def downgrade() -> None:
    op.drop_table('reviews')
    with op.batch_alter_table('equipments', schema=None) as batch_op:
        batch_op.drop_column('rating_count')
        batch_op.drop_column('rating_sum')
