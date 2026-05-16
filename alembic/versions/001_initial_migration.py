"""Initial migration

Revision ID: 001_initial_migration
Revises: 
Create Date: 2026-05-16 19:22:00.000000

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision = '001_initial_migration'
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Create enum types
    notification_channel = postgresql.ENUM('sms', 'email', name='notificationchannel')
    notification_channel.create(op.get_bind())
    
    notification_priority = postgresql.ENUM('high', 'normal', 'low', name='notificationpriority')
    notification_priority.create(op.get_bind())
    
    notification_status = postgresql.ENUM('queued', 'sent', 'delivered', 'failed', 'discarded', name='notificationstatus')
    notification_status.create(op.get_bind())
    
    # Create notifications table
    op.create_table('notifications',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('external_id', sa.String(), nullable=False),
        sa.Column('channel', notification_channel, nullable=False),
        sa.Column('priority', notification_priority, nullable=False, server_default='normal'),
        sa.Column('recipient_id', sa.String(), nullable=False),
        sa.Column('recipient_address', sa.String(), nullable=False),
        sa.Column('subject', sa.String(), nullable=True),
        sa.Column('message', sa.Text(), nullable=False),
        sa.Column('status', notification_status, nullable=False, server_default='queued'),
        sa.Column('provider_message_id', sa.String(), nullable=True),
        sa.Column('provider_response', sa.Text(), nullable=True),
        sa.Column('retry_count', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('max_retries', sa.Integer(), nullable=False, server_default='3'),
        sa.Column('scheduled_at', sa.DateTime(), nullable=False, server_default=sa.text('now()')),
        sa.Column('sent_at', sa.DateTime(), nullable=True),
        sa.Column('delivered_at', sa.DateTime(), nullable=True),
        sa.Column('failed_at', sa.DateTime(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False, server_default=sa.text('now()')),
        sa.Column('updated_at', sa.DateTime(), nullable=False, server_default=sa.text('now()')),
        sa.PrimaryKeyConstraint('id')
    )
    
    # Create indexes
    op.create_index('idx_notification_recipient_status', 'notifications', ['recipient_id', 'status'])
    op.create_index('idx_notification_priority_status', 'notifications', ['priority', 'status', 'scheduled_at'])
    op.create_index('idx_notification_external_id', 'notifications', ['external_id'], unique=True)
    op.create_index(op.f('ix_notifications_external_id'), 'notifications', ['external_id'])
    op.create_index(op.f('ix_notifications_id'), 'notifications', ['id'])
    op.create_index(op.f('ix_notifications_recipient_id'), 'notifications', ['recipient_id'])
    
    # Create notification_history table
    op.create_table('notification_history',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('notification_id', sa.Integer(), nullable=False),
        sa.Column('old_status', notification_status, nullable=True),
        sa.Column('new_status', notification_status, nullable=False),
        sa.Column('provider_response', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False, server_default=sa.text('now()')),
        sa.ForeignKeyConstraint(['notification_id'], ['notifications.id'], ),
        sa.PrimaryKeyConstraint('id')
    )
    
    op.create_index(op.f('ix_notification_history_id'), 'notification_history', ['id'])
    op.create_index(op.f('ix_notification_history_notification_id'), 'notification_history', ['notification_id'])
    
    # Create rate_limits table
    op.create_table('rate_limits',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('recipient_id', sa.String(), nullable=False),
        sa.Column('channel', notification_channel, nullable=False),
        sa.Column('count', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('window_start', sa.DateTime(), nullable=False, server_default=sa.text('now()')),
        sa.Column('window_end', sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint('id')
    )
    
    op.create_index('idx_rate_limit_recipient_channel', 'rate_limits', ['recipient_id', 'channel'])
    op.create_index(op.f('ix_rate_limits_id'), 'rate_limits', ['id'])
    op.create_index(op.f('ix_rate_limits_recipient_id'), 'rate_limits', ['recipient_id'])


def downgrade() -> None:
    # Drop tables
    op.drop_table('rate_limits')
    op.drop_table('notification_history')
    op.drop_table('notifications')
    
    # Drop enum types
    notification_channel = postgresql.ENUM('sms', 'email', name='notificationchannel')
    notification_channel.drop(op.get_bind())
    
    notification_priority = postgresql.ENUM('high', 'normal', 'low', name='notificationpriority')
    notification_priority.drop(op.get_bind())
    
    notification_status = postgresql.ENUM('queued', 'sent', 'delivered', 'failed', 'discarded', name='notificationstatus')
    notification_status.drop(op.get_bind())