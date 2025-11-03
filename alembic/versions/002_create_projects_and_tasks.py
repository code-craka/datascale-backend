"""Create projects and tasks tables - Annotation workflow core

Revision ID: 002_create_projects_and_tasks
Revises: 001_create_tenants_and_users
Create Date: 2025-11-03 10:05:00.000000

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID, JSONB

# revision identifiers, used by Alembic.
revision = '002'
down_revision = '001'
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Create projects table
    op.create_table(
        'projects',
        sa.Column('id', UUID(as_uuid=True), primary_key=True),
        sa.Column('tenant_id', UUID(as_uuid=True), nullable=False),
        sa.Column('name', sa.String(255), nullable=False),
        sa.Column('description', sa.Text),
        sa.Column('project_type', sa.String(100), nullable=False),
        sa.Column('accuracy_requirement', sa.Integer, nullable=False),
        sa.Column('sla_deadline', sa.DateTime(timezone=True), nullable=False),
        sa.Column('total_tasks', sa.Integer, server_default='0'),
        sa.Column('completed_tasks', sa.Integer, server_default='0'),
        sa.Column('failed_tasks', sa.Integer, server_default='0'),
        sa.Column('budget', sa.DECIMAL(10, 2)),
        sa.Column('cost_per_task', sa.DECIMAL(8, 4)),
        sa.Column('total_spent', sa.DECIMAL(10, 2), server_default='0'),
        sa.Column('status', sa.Enum('draft', 'active', 'paused', 'completed', 'cancelled', name='projectstatus'), server_default='draft'),
        sa.Column('guidelines', JSONB, server_default='{}'),
        sa.Column('task_config', JSONB, server_default='{}'),
        sa.Column('created_by', UUID(as_uuid=True)),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('NOW()')),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('NOW()')),
        sa.Column('deleted_at', sa.DateTime(timezone=True)),
        sa.ForeignKeyConstraint(['tenant_id'], ['tenants.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['created_by'], ['users.id']),
        sa.CheckConstraint('tenant_id IS NOT NULL', name='tenant_isolation'),
        comment='Annotation projects with budgets, deadlines, and SLA requirements'
    )

    # Create tasks table
    op.create_table(
        'tasks',
        sa.Column('id', UUID(as_uuid=True), primary_key=True),
        sa.Column('project_id', UUID(as_uuid=True), nullable=False),
        sa.Column('tenant_id', UUID(as_uuid=True), nullable=False),
        sa.Column('task_data', JSONB, nullable=False, comment='Input data for annotation'),
        sa.Column('task_type', sa.String(100), nullable=False),
        sa.Column('priority', sa.Integer, server_default='5'),
        sa.Column('assigned_to', UUID(as_uuid=True)),
        sa.Column('assigned_at', sa.DateTime(timezone=True)),
        sa.Column('review_stage', sa.Enum('pending', 'annotating', 'peer_review', 'expert_review', 'consensus', 'approved', 'rejected', name='reviewstage'), server_default='pending'),
        sa.Column('quality_score', sa.DECIMAL(5, 2)),
        sa.Column('status', sa.Enum('pending', 'assigned', 'in_progress', 'completed', 'failed', 'cancelled', name='taskstatus'), server_default='pending'),
        sa.Column('attempts', sa.Integer, server_default='0'),
        sa.Column('max_attempts', sa.Integer, server_default='3'),
        sa.Column('estimated_duration', sa.Integer, comment='Estimated duration in minutes'),
        sa.Column('started_at', sa.DateTime(timezone=True)),
        sa.Column('completed_at', sa.DateTime(timezone=True)),
        sa.Column('deadline', sa.DateTime(timezone=True)),
        sa.Column('cost', sa.DECIMAL(8, 4)),
        sa.Column('paid_to_annotator', sa.DECIMAL(8, 4)),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('NOW()')),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('NOW()')),
        sa.ForeignKeyConstraint(['project_id'], ['projects.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['tenant_id'], ['tenants.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['assigned_to'], ['users.id']),
        sa.CheckConstraint('priority >= 1 AND priority <= 10', name='priority_range'),
        comment='Individual annotation tasks with assignment and quality tracking'
    )

    # Create indexes for projects
    op.create_index('ix_projects_tenant_status', 'projects', ['tenant_id', 'status'])

    # Create indexes for tasks
    op.create_index('ix_tasks_project_status', 'tasks', ['project_id', 'status'])
    op.create_index('ix_tasks_assigned_status', 'tasks', ['assigned_to', 'status'])
    op.create_index('ix_tasks_tenant_review', 'tasks', ['tenant_id', 'review_stage'])
    op.create_index('ix_tasks_deadline', 'tasks', ['deadline'])

    # Create JSONB GIN index for task_data queries
    op.execute('CREATE INDEX ix_tasks_task_data_gin ON tasks USING GIN (task_data)')


def downgrade() -> None:
    # Drop indexes
    op.execute('DROP INDEX IF EXISTS ix_tasks_task_data_gin')
    op.drop_index('ix_tasks_deadline', 'tasks')
    op.drop_index('ix_tasks_tenant_review', 'tasks')
    op.drop_index('ix_tasks_assigned_status', 'tasks')
    op.drop_index('ix_tasks_project_status', 'tasks')
    op.drop_index('ix_projects_tenant_status', 'projects')

    # Drop tables
    op.drop_table('tasks')
    op.drop_table('projects')

    # Drop enums
    op.execute('DROP TYPE IF EXISTS taskstatus')
    op.execute('DROP TYPE IF EXISTS reviewstage')
    op.execute('DROP TYPE IF EXISTS projectstatus')
