"""Persist notification episodes and per-user read receipts."""
from alembic import op
import sqlalchemy as sa

revision = '0005'
down_revision = '0004'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table('notifications',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('source_key', sa.String(100), nullable=False),
        sa.Column('kind', sa.String(30), nullable=False),
        sa.Column('title', sa.String(160), nullable=False),
        sa.Column('message', sa.Text(), nullable=False),
        sa.Column('target', sa.String(20), nullable=False),
        sa.Column('schedule_day', sa.Date()),
        sa.Column('resident_id', sa.Integer(), sa.ForeignKey('residents.id', ondelete='RESTRICT')),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column('resolved_at', sa.DateTime(timezone=True)))
    op.create_index('ix_notifications_source_key', 'notifications', ['source_key'])
    op.create_index('uq_active_notification_source', 'notifications', ['source_key'], unique=True,
        postgresql_where=sa.text('resolved_at IS NULL'), sqlite_where=sa.text('resolved_at IS NULL'))
    op.create_table('notification_reads',
        sa.Column('notification_id', sa.Integer(), sa.ForeignKey('notifications.id', ondelete='RESTRICT'), primary_key=True),
        sa.Column('user_id', sa.Integer(), sa.ForeignKey('users.id', ondelete='RESTRICT'), primary_key=True),
        sa.Column('read_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False))


def downgrade():
    op.drop_table('notification_reads')
    op.drop_index('uq_active_notification_source', table_name='notifications')
    op.drop_index('ix_notifications_source_key', table_name='notifications')
    op.drop_table('notifications')
