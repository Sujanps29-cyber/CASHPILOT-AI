from alembic import op
import sqlalchemy as sa
revision='0004'
down_revision='0003'
branch_labels=None
depends_on=None
def upgrade():
    op.add_column('invoices',sa.Column('late_bps',sa.Integer,nullable=False,server_default='0'))
    op.add_column('invoices',sa.Column('discount_bps',sa.Integer,nullable=False,server_default='0'))
    op.add_column('invoices',sa.Column('discount_deadline',sa.Date,nullable=True))
def downgrade():
    for k in ('discount_deadline','discount_bps','late_bps'):op.drop_column('invoices',k)
