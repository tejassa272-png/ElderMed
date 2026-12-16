"""Store prescription images and unverified OCR results."""
from alembic import op
import sqlalchemy as sa

revision = '0002'
down_revision = '0001'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table('prescription_documents',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('resident_id', sa.Integer(), sa.ForeignKey('residents.id', ondelete='RESTRICT'), nullable=False),
        sa.Column('uploaded_by', sa.Integer(), sa.ForeignKey('users.id', ondelete='RESTRICT'), nullable=False),
        sa.Column('image_png', sa.LargeBinary(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False))
    op.create_index('ix_prescription_documents_resident_id', 'prescription_documents', ['resident_id'])
    op.create_table('prescription_extractions',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('document_id', sa.Integer(), sa.ForeignKey('prescription_documents.id', ondelete='RESTRICT'), unique=True, nullable=False),
        sa.Column('status', sa.String(20), nullable=False),
        sa.Column('raw_text', sa.Text(), nullable=False),
        sa.Column('lines', sa.JSON(), nullable=False),
        sa.Column('candidates', sa.JSON(), nullable=False),
        sa.Column('engine_name', sa.String(60), nullable=False),
        sa.CheckConstraint("status IN ('unverified', 'no_text')", name='ck_extraction_status'))


def downgrade():
    op.drop_table('prescription_extractions')
    op.drop_index('ix_prescription_documents_resident_id', table_name='prescription_documents')
    op.drop_table('prescription_documents')
