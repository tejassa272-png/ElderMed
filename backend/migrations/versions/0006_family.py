"""Add family role and explicitly authorized resident links."""
from alembic import op
import sqlalchemy as sa
revision = '0006'
down_revision = '0005'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table('users') as batch:
        batch.drop_constraint('ck_user_role', type_='check')
        batch.create_check_constraint('ck_user_role', "role IN ('admin', 'doctor', 'caregiver', 'family')")
    op.create_table('family_links',
        sa.Column('user_id', sa.Integer(), sa.ForeignKey('users.id', ondelete='RESTRICT'), primary_key=True),
        sa.Column('resident_id', sa.Integer(), sa.ForeignKey('residents.id', ondelete='RESTRICT'), primary_key=True),
        sa.Column('relationship', sa.String(80), nullable=False),
        sa.Column('granted_by', sa.Integer(), sa.ForeignKey('users.id', ondelete='RESTRICT'), nullable=False),
        sa.Column('granted_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column('revoked_at', sa.DateTime(timezone=True)))


def downgrade():
    # Preserve account history; do not silently delete family accounts.
    if op.get_bind().execute(sa.text("SELECT COUNT(*) FROM users WHERE role='family'")).scalar():
        raise RuntimeError('Cannot downgrade while family accounts exist')
    op.drop_table('family_links')
    with op.batch_alter_table('users') as batch:
        batch.drop_constraint('ck_user_role', type_='check')
        batch.create_check_constraint('ck_user_role', "role IN ('admin', 'doctor', 'caregiver')")
