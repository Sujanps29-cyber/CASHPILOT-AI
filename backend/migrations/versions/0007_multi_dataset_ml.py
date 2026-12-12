"""Additive migration 0007: persistent dataset registry and ML experiment tracking."""
from alembic import op
import sqlalchemy as sa

revision = '0007'
down_revision = '0006'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'dataset_registry',
        sa.Column('id', sa.Integer, primary_key=True),
        sa.Column('dataset_key', sa.String(64), nullable=False, unique=True),
        sa.Column('name', sa.String(160), nullable=False),
        sa.Column('source_filename', sa.String(255), nullable=False),
        sa.Column('file_path', sa.String(500), nullable=False),
        sa.Column('provenance', sa.Text, nullable=False),
        sa.Column('license_status', sa.String(120), nullable=False),
        sa.Column('is_synthetic', sa.Boolean, nullable=False, server_default=sa.text('false')),
        sa.Column('is_production_ready', sa.Boolean, nullable=False, server_default=sa.text('false')),
        sa.Column('sha256', sa.String(64), nullable=False, unique=True),
        sa.Column('registered_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('schema_version', sa.String(40), nullable=False),
        sa.Column('record_count', sa.Integer, nullable=False),
        sa.Column('usable_count', sa.Integer, nullable=False),
        sa.Column('column_count', sa.Integer, nullable=False),
        sa.Column('currency_availability', sa.JSON, nullable=False),
        sa.Column('historical_date_range', sa.JSON, nullable=False),
        sa.Column('missing_stats', sa.JSON, nullable=False),
        sa.Column('duplicate_stats', sa.JSON, nullable=False),
        sa.Column('customer_count', sa.Integer, nullable=False),
        sa.Column('settlement_availability', sa.JSON, nullable=False),
        sa.Column('validation_status', sa.String(40), nullable=False),
        sa.Column('training_eligibility', sa.JSON, nullable=False),
        sa.Column('warnings', sa.JSON, nullable=False),
        sa.Column('version_history', sa.JSON, nullable=False),
        sa.Column('validation_report', sa.JSON, nullable=False),
    )
    op.create_index('ix_dataset_registry_dataset_key', 'dataset_registry', ['dataset_key'])
    op.create_index('ix_dataset_registry_sha256', 'dataset_registry', ['sha256'])

    op.create_table(
        'ml_experiments',
        sa.Column('id', sa.Integer, primary_key=True),
        sa.Column('experiment_code', sa.String(32), nullable=False),
        sa.Column('name', sa.String(200), nullable=False),
        sa.Column('business_id', sa.Integer, sa.ForeignKey('businesses.id', ondelete='CASCADE'), nullable=True),
        sa.Column('status', sa.String(32), nullable=False),
        sa.Column('progress_message', sa.String(255), nullable=False),
        sa.Column('config', sa.JSON, nullable=False),
        sa.Column('dataset_fingerprints', sa.JSON, nullable=False),
        sa.Column('dataset_versions', sa.JSON, nullable=False),
        sa.Column('feature_schema', sa.String(64), nullable=False),
        sa.Column('feature_count', sa.Integer, nullable=False),
        sa.Column('partition_summary', sa.JSON, nullable=False),
        sa.Column('metrics', sa.JSON, nullable=False),
        sa.Column('warnings', sa.JSON, nullable=False),
        sa.Column('reproducibility', sa.JSON, nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index('ix_ml_experiments_experiment_code', 'ml_experiments', ['experiment_code'])
    op.create_index('ix_ml_experiments_business_id', 'ml_experiments', ['business_id'])


def downgrade():
    op.drop_index('ix_ml_experiments_business_id', table_name='ml_experiments')
    op.drop_index('ix_ml_experiments_experiment_code', table_name='ml_experiments')
    op.drop_table('ml_experiments')
    op.drop_index('ix_dataset_registry_sha256', table_name='dataset_registry')
    op.drop_index('ix_dataset_registry_dataset_key', table_name='dataset_registry')
    op.drop_table('dataset_registry')
