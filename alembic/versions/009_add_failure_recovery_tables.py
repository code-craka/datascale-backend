"""Add failure recovery tables - task_drafts and dead_letter_tasks

Revision ID: 009_add_failure_recovery_tables
Revises: 008_create_functions_and_triggers
Create Date: 2025-11-02 14:30:00.000000

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID, JSONB


# revision identifiers, used by Alembic.
revision = '009'
down_revision = '008'
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Create task_drafts table
    op.create_table(
        'task_drafts',
        sa.Column('id', UUID(as_uuid=True), primary_key=True),
        sa.Column('task_id', UUID(as_uuid=True), nullable=False, index=True),
        sa.Column('user_id', UUID(as_uuid=True), nullable=False),
        sa.Column('draft_data', JSONB, nullable=False),
        sa.Column('completion_percentage', sa.Integer, default=0),
        sa.Column('time_spent', sa.Integer, default=0),
        sa.Column('version', sa.Integer, default=1),
        sa.Column('notes', sa.Text),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now(), onupdate=sa.func.now()),
        sa.ForeignKeyConstraint(['task_id'], ['tasks.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'])
    )

    # Create dead_letter_tasks table
    op.create_table(
        'dead_letter_tasks',
        sa.Column('id', UUID(as_uuid=True), primary_key=True),
        sa.Column('task_id', UUID(as_uuid=True), nullable=False, index=True),
        sa.Column('tenant_id', UUID(as_uuid=True), nullable=False, index=True),
        sa.Column('failure_reason', sa.Enum(
            'repeated_assignment_failure',
            'max_rework_attempts_exceeded',
            'quality_failure_unrecoverable',
            'sla_breach_critical',
            'annotator_unavailable',
            'technical_error',
            'other',
            name='failurereason'
        ), nullable=False),
        sa.Column('failure_count', sa.Integer, default=1),
        sa.Column('failure_details', JSONB),
        sa.Column('status', sa.Enum(
            'pending_review',
            'under_investigation',
            'resolved',
            'archived',
            name='deadletterstatus'
        ), default='pending_review'),
        sa.Column('reviewed_by', UUID(as_uuid=True)),
        sa.Column('review_notes', sa.Text),
        sa.Column('resolution_action', sa.Text),
        sa.Column('first_failed_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column('last_failed_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column('reviewed_at', sa.DateTime(timezone=True)),
        sa.Column('resolved_at', sa.DateTime(timezone=True)),
        sa.Column('archived_at', sa.DateTime(timezone=True)),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now(), onupdate=sa.func.now()),
        sa.ForeignKeyConstraint(['task_id'], ['tasks.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['tenant_id'], ['tenants.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['reviewed_by'], ['users.id'])
    )

    # Create indexes for better query performance
    op.create_index('idx_task_drafts_task_id', 'task_drafts', ['task_id'])
    op.create_index('idx_dead_letter_tasks_task_id', 'dead_letter_tasks', ['task_id'])
    op.create_index('idx_dead_letter_tasks_tenant_id', 'dead_letter_tasks', ['tenant_id'])
    op.create_index('idx_dead_letter_tasks_status', 'dead_letter_tasks', ['status'])
    op.create_index('idx_dead_letter_tasks_first_failed_at', 'dead_letter_tasks', ['first_failed_at'])


def downgrade() -> None:
    # Drop indexes
    op.drop_index('idx_dead_letter_tasks_first_failed_at', 'dead_letter_tasks')
    op.drop_index('idx_dead_letter_tasks_status', 'dead_letter_tasks')
    op.drop_index('idx_dead_letter_tasks_tenant_id', 'dead_letter_tasks')
    op.drop_index('idx_dead_letter_tasks_task_id', 'dead_letter_tasks')
    op.drop_index('idx_task_drafts_task_id', 'task_drafts')

    # Drop tables
    op.drop_table('dead_letter_tasks')
    op.drop_table('task_drafts')

    # Drop enums
    op.execute('DROP TYPE IF EXISTS deadletterstatus')
    op.execute('DROP TYPE IF EXISTS failurereason')
