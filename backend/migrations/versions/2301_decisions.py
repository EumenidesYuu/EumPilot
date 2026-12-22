"""Automatic import receipts and approved operating actions."""
from alembic import op
import sqlalchemy as sa
revision='2301'
down_revision='2201'

def upgrade():
    op.create_table('receipts23',sa.Column('digest',sa.String(64),primary_key=True),
        sa.Column('shop',sa.String(60),nullable=False),sa.Column('filename',sa.String(200)),
        sa.Column('created',sa.String(24)),sa.Column('job',sa.String(32)),
        sa.Column('message',sa.String(200)))
    op.create_table('actions23',sa.Column('id',sa.String(32),primary_key=True),
        sa.Column('actor',sa.String(32)),sa.Column('created',sa.String(24)),
        sa.Column('measure',sa.String(300)),sa.Column('goal',sa.Integer,nullable=False))

def downgrade():
    raise RuntimeError('Restore a verified snapshot to a separate workspace')
