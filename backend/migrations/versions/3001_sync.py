import sqlalchemy as sa
from alembic import op
revision='3001'
down_revision='2701'

def upgrade():
    op.create_table('sync30',sa.Column('shop',sa.String(48),primary_key=True),
        sa.Column('enabled',sa.Boolean,nullable=False),sa.Column('due',sa.BigInteger,nullable=False),
        sa.Column('receipt',sa.JSON),sa.Column('fingerprints',sa.JSON))

def downgrade():
    op.drop_table('sync30')
