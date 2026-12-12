from alembic import op
import sqlalchemy as sa
revision='0005'
down_revision='0004'
branch_labels=None
depends_on=None
def upgrade():
    op.create_table('twin_scenarios',sa.Column('id',sa.Integer,primary_key=True),sa.Column('business_id',sa.Integer,sa.ForeignKey('businesses.id',ondelete='CASCADE'),nullable=False),sa.Column('name',sa.String(100),nullable=False),sa.Column('created',sa.DateTime(timezone=True),nullable=False),sa.Column('result',sa.JSON,nullable=False))
    op.create_index('ix_twin_scenarios_business_id','twin_scenarios',['business_id'])
def downgrade():
    op.drop_table('twin_scenarios')
