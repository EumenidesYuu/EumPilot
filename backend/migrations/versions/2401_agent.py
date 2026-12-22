"""Authorized, scoped operating tasks."""
from alembic import op
import sqlalchemy as sa
revision='2401'
down_revision='2301'

def upgrade():
    op.create_table('cases24',
        sa.Column('id',sa.String(32),primary_key=True),
        sa.Column('shop',sa.String(48),nullable=False),
        sa.Column('store',sa.String(32),nullable=False),
        sa.Column('risk',sa.String(20),nullable=False),
        sa.Column('state',sa.String(20),nullable=False),
        sa.Column('owner',sa.String(32)),
        sa.Column('due',sa.String(24)),
        sa.Column('changed',sa.String(24),nullable=False),
        sa.Column('version',sa.Integer,nullable=False),
        sa.Column('details',sa.JSON,nullable=False))
    op.create_index('cases24_state','cases24',['state','changed'])

def downgrade():
    raise RuntimeError('Restore an isolated snapshot')
