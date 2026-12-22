"""Server queue and explicit per-snapshot assignments."""
from alembic import op
import sqlalchemy as sa
revision='2201'
down_revision='2101'

def upgrade():
    op.create_table('staff22',sa.Column('name',sa.String(32),primary_key=True),
        sa.Column('department',sa.String(60),nullable=False))
    op.create_table('access22',sa.Column('name',sa.String(32),primary_key=True),
        sa.Column('store',sa.String(32),primary_key=True))
    op.create_table('work22',sa.Column('id',sa.String(32),primary_key=True),
        sa.Column('store',sa.String(32),nullable=False),sa.Column('plan',sa.JSON,nullable=False),
        sa.Column('attempts',sa.Integer,nullable=False),sa.Column('started',sa.String(24)),
        sa.Column('finished',sa.String(24)))
    op.create_table('pulse22',sa.Column('id',sa.Integer,primary_key=True),
        sa.Column('beat',sa.BigInteger,nullable=False))
    op.execute('insert into pulse22 values(1,0)')

def downgrade():
    raise RuntimeError('Restore a verified snapshot into a separate workspace')
