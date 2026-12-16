"""Track stock movements and administration discrepancies."""
from alembic import op
import sqlalchemy as sa

revision = '0004'
down_revision = '0003'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table('inventory_transactions',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('batch_id', sa.Integer(), sa.ForeignKey('inventory_batches.id', ondelete='RESTRICT'), nullable=False),
        sa.Column('actor_id', sa.Integer(), sa.ForeignKey('users.id', ondelete='RESTRICT'), nullable=False),
        sa.Column('administration_id', sa.Integer(), sa.ForeignKey('administration_records.id', ondelete='RESTRICT')),
        sa.Column('kind', sa.String(20), nullable=False),
        sa.Column('quantity_delta', sa.Numeric(12, 3), nullable=False),
        sa.Column('balance_after', sa.Numeric(12, 3), nullable=False),
        sa.Column('reason', sa.Text(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("(kind = 'receipt' AND quantity_delta > 0 AND administration_id IS NULL) OR (kind = 'adjustment' AND quantity_delta <> 0 AND administration_id IS NULL) OR (kind = 'administration' AND quantity_delta < 0 AND administration_id IS NOT NULL)", name='ck_inventory_transaction_kind'),
        sa.CheckConstraint('balance_after >= 0', name='ck_inventory_transaction_balance'),
        sa.UniqueConstraint('batch_id', 'administration_id', name='uq_inventory_administration_batch'))
    op.create_index('ix_inventory_transactions_batch_id', 'inventory_transactions', ['batch_id'])
    op.create_index('ix_inventory_transactions_administration_id', 'inventory_transactions', ['administration_id'])
    op.create_table('inventory_exceptions',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('administration_id', sa.Integer(), sa.ForeignKey('administration_records.id', ondelete='RESTRICT'), nullable=False, unique=True),
        sa.Column('medication_id', sa.Integer(), sa.ForeignKey('medications.id', ondelete='RESTRICT'), nullable=False),
        sa.Column('reason', sa.Text(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column('resolved_at', sa.DateTime(timezone=True)),
        sa.Column('resolved_by', sa.Integer(), sa.ForeignKey('users.id', ondelete='RESTRICT')),
        sa.Column('resolution_notes', sa.Text()))
    op.create_index('ix_inventory_exceptions_medication_id', 'inventory_exceptions', ['medication_id'])


def downgrade():
    op.drop_index('ix_inventory_exceptions_medication_id', table_name='inventory_exceptions')
    op.drop_table('inventory_exceptions')
    op.drop_index('ix_inventory_transactions_administration_id', table_name='inventory_transactions')
    op.drop_index('ix_inventory_transactions_batch_id', table_name='inventory_transactions')
    op.drop_table('inventory_transactions')
