from alembic import op
import sqlalchemy as sa
revision='0003'
down_revision='0002'
branch_labels=None
depends_on=None
def upgrade():
    op.create_table('model_versions',sa.Column('id',sa.Integer,primary_key=True),sa.Column('business_id',sa.Integer,sa.ForeignKey('businesses.id'),nullable=False),sa.Column('created_at',sa.DateTime(timezone=True),nullable=False),sa.Column('schema_version',sa.String(40),nullable=False),sa.Column('metrics',sa.JSON,nullable=False),sa.Column('artifact',sa.LargeBinary,nullable=False))
    op.create_index('ix_model_versions_business_id','model_versions',['business_id'])
def downgrade():op.drop_table('model_versions')
