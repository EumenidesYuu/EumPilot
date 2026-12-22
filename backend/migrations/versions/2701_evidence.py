"""Keep the financial verification history separate from operating snapshots."""
import sqlalchemy as sa
from alembic import op
revision='2701'
down_revision='2401'

def upgrade():
    op.create_table('evidence27',sa.Column('seq',sa.Integer,primary_key=True),
        sa.Column('baseline',sa.String(32),nullable=False),
        sa.Column('report',sa.String(32),nullable=False),
        sa.Column('actor',sa.String(32),nullable=False),
        sa.Column('created',sa.String(24),nullable=False),
        sa.Column('receipt',sa.JSON,nullable=False))
    op.create_index('evidence_pair','evidence27',['baseline','report','seq'])

def downgrade():
    raise RuntimeError('Restore in a separate workspace')
