from alembic import op
import sqlalchemy as sa
revision='0001'
down_revision=None
branch_labels=None
depends_on=None
def upgrade():
    op.create_table('users',sa.Column('id',sa.Integer,primary_key=True),sa.Column('email',sa.String(254),nullable=False,unique=True),sa.Column('password_hash',sa.String(512),nullable=False))
    op.create_table('login_sessions',sa.Column('token_hash',sa.String(64),primary_key=True),sa.Column('user_id',sa.Integer,sa.ForeignKey('users.id',ondelete='CASCADE'),nullable=False),sa.Column('expires',sa.DateTime(timezone=True),nullable=False)); op.create_index('ix_login_sessions_user_id','login_sessions',['user_id'])
    op.create_table('businesses',sa.Column('id',sa.Integer,primary_key=True),sa.Column('name',sa.String(120),nullable=False),sa.Column('industry',sa.String(100),nullable=False),sa.Column('size',sa.String(20),nullable=False),sa.Column('currency',sa.String(3),nullable=False),sa.Column('opening_balance',sa.BigInteger,nullable=False),sa.Column('opening_date',sa.Date,nullable=False),sa.Column('reserve',sa.BigInteger,nullable=False),sa.Column('horizon',sa.Integer,nullable=False))
    op.create_table('business_members',sa.Column('id',sa.Integer,primary_key=True),sa.Column('user_id',sa.Integer,sa.ForeignKey('users.id',ondelete='CASCADE'),nullable=False),sa.Column('business_id',sa.Integer,sa.ForeignKey('businesses.id',ondelete='CASCADE'),nullable=False),sa.Column('role',sa.String(20),nullable=False),sa.UniqueConstraint('user_id','business_id')); op.create_index('ix_business_members_user_id','business_members',['user_id']); op.create_index('ix_business_members_business_id','business_members',['business_id'])
def downgrade():
    for table in ['business_members','businesses','login_sessions','users']: op.drop_table(table)
