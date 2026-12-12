from alembic import op
import sqlalchemy as sa
revision='0002'
down_revision='0001'
branch_labels=None
depends_on=None
def upgrade():
    op.create_table('parties',sa.Column('id',sa.Integer,primary_key=True),sa.Column('business_id',sa.Integer,sa.ForeignKey('businesses.id'),nullable=False),sa.Column('kind',sa.String(10),nullable=False),sa.Column('name',sa.String(120),nullable=False),sa.Column('terms',sa.Integer,nullable=False),sa.Column('priority',sa.Integer,nullable=False),sa.UniqueConstraint('business_id','kind','name'))
    op.create_table('invoices',sa.Column('id',sa.Integer,primary_key=True),sa.Column('business_id',sa.Integer,sa.ForeignKey('businesses.id'),nullable=False),sa.Column('party_id',sa.Integer,sa.ForeignKey('parties.id'),nullable=False),sa.Column('reference',sa.String(100),nullable=False),sa.Column('amount',sa.BigInteger,nullable=False),sa.Column('issue_date',sa.Date,nullable=False),sa.Column('due_date',sa.Date,nullable=False),sa.UniqueConstraint('business_id','reference'),sa.CheckConstraint('amount > 0'),sa.CheckConstraint('due_date >= issue_date'))
    op.create_table('transactions',sa.Column('id',sa.Integer,primary_key=True),sa.Column('business_id',sa.Integer,sa.ForeignKey('businesses.id'),nullable=False),sa.Column('reference',sa.String(100),nullable=False),sa.Column('direction',sa.String(10),nullable=False),sa.Column('amount',sa.BigInteger,nullable=False),sa.Column('day',sa.Date,nullable=False),sa.Column('category',sa.String(100),nullable=False),sa.Column('invoice_id',sa.Integer,sa.ForeignKey('invoices.id'),nullable=True),sa.UniqueConstraint('business_id','reference'),sa.CheckConstraint('amount > 0'))
    for t in ('parties','invoices','transactions'):op.create_index('ix_'+t+'_business_id',t,['business_id'])
    op.create_index('ix_transactions_invoice_id','transactions',['invoice_id'])
def downgrade():
    for t in ('transactions','invoices','parties'):op.drop_table(t)
