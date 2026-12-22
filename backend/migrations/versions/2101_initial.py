"""Create local workspace and review queue."""
from alembic import op
import sqlalchemy as sa
revision='2101'
down_revision=None

def upgrade():
    op.create_table('enrollment',sa.Column('id',sa.Integer,primary_key=True))
    op.execute('insert into enrollment (id) values(1)')
    op.create_table('members',sa.Column('name',sa.String(32),primary_key=True),
        sa.Column('role',sa.String(12),nullable=False),sa.Column('salt',sa.LargeBinary,nullable=False),
        sa.Column('hash',sa.LargeBinary,nullable=False),sa.Column('enabled',sa.Integer,nullable=False))
    op.create_table('events',sa.Column('seq',sa.Integer,primary_key=True),
        sa.Column('at',sa.String(24)),sa.Column('actor',sa.String(64)),
        sa.Column('action',sa.String(256)),sa.Column('result',sa.Integer))
    op.create_table('reviews',sa.Column('id',sa.String(32),primary_key=True),
        sa.Column('owner',sa.String(32),nullable=False),sa.Column('title',sa.String(160),nullable=False),
        sa.Column('created',sa.String(24),nullable=False),sa.Column('status',sa.String(20),nullable=False),
        sa.Column('reviewer',sa.String(32)),sa.Column('note',sa.String(300)),sa.Column('changed',sa.String(24)),
        sa.Column('payload',sa.JSON,nullable=False))
    op.create_index('review_queue','reviews',['status','created'])

def downgrade():
    raise RuntimeError('Preserve workspace data. Restore a verified backup to a separate database.')
