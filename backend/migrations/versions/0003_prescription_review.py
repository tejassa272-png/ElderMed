"""Add immutable document review decisions and source-order links."""
from alembic import op
import sqlalchemy as sa

revision = '0003'
down_revision = '0002'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table('prescription_reviews',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('document_id', sa.Integer(), sa.ForeignKey('prescription_documents.id', ondelete='RESTRICT'), nullable=False, unique=True),
        sa.Column('reviewed_by', sa.Integer(), sa.ForeignKey('users.id', ondelete='RESTRICT'), nullable=False),
        sa.Column('decision', sa.String(20), nullable=False),
        sa.Column('notes', sa.Text(), nullable=False),
        sa.Column('reviewed_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("decision IN ('approved', 'rejected')", name='ck_review_decision'),
        sa.CheckConstraint("decision <> 'rejected' OR length(trim(notes)) > 0", name='ck_review_rejection_reason'))
    op.create_table('prescription_review_orders',
        sa.Column('review_id', sa.Integer(), sa.ForeignKey('prescription_reviews.id', ondelete='RESTRICT'), primary_key=True),
        sa.Column('prescription_id', sa.Integer(), sa.ForeignKey('prescriptions.id', ondelete='RESTRICT'), primary_key=True, unique=True))


def downgrade():
    op.drop_table('prescription_review_orders')
    op.drop_table('prescription_reviews')
