"""Create quality assurance and task queue tables

Revision ID: 004_create_quality_and_queue
Revises: 003_create_annotations
Create Date: 2025-11-03 10:45:00.000000

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID, JSONB

# revision identifiers, used by Alembic.
revision = '004'
down_revision = '003'
branch_labels = None
depends_on = None


def upgrade() -> None:
    """
    Create quality_audits and task_queue tables for QA pipeline and intelligent routing.
    """

    # Create quality_audits table
    op.create_table(
        'quality_audits',
        sa.Column('id', UUID(as_uuid=True), primary_key=True, server_default=sa.text('gen_random_uuid()')),
        sa.Column('task_id', UUID(as_uuid=True), sa.ForeignKey('tasks.id', ondelete='CASCADE'), nullable=False),
        sa.Column('annotation_id', UUID(as_uuid=True), sa.ForeignKey('annotations.id', ondelete='CASCADE'), nullable=True),
        sa.Column(
            'audit_type',
            sa.Enum('automated', 'peer_review', 'expert_review', 'consensus', name='audittype'),
            nullable=False,
            comment='Type of quality audit: automated, peer_review, expert_review, or consensus'
        ),
        sa.Column('auditor_id', UUID(as_uuid=True), sa.ForeignKey('users.id'), nullable=True, comment='Reviewer user ID (null for automated audits)'),
        sa.Column('accuracy_score', sa.DECIMAL(5, 2), comment='Label correctness (0-100)'),
        sa.Column('completeness_score', sa.DECIMAL(5, 2), comment='All required fields filled (0-100)'),
        sa.Column('consistency_score', sa.DECIMAL(5, 2), comment='Logical consistency (0-100)'),
        sa.Column('overall_score', sa.DECIMAL(5, 2), comment='Weighted average score (0-100)'),
        sa.Column('passed', sa.Boolean, nullable=False, comment='Whether audit passed threshold (80%)'),
        sa.Column('issues', JSONB, server_default='[]', comment='List of detected issues'),
        sa.Column('feedback', sa.Text, nullable=True, comment='Human reviewer feedback'),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('NOW()'), nullable=False),
        comment='Four-stage QA pipeline: automated, peer review, expert review, consensus'
    )

    # Create task_queue table with calculated priority
    op.create_table(
        'task_queue',
        sa.Column('id', UUID(as_uuid=True), primary_key=True, server_default=sa.text('gen_random_uuid()')),
        sa.Column('task_id', UUID(as_uuid=True), sa.ForeignKey('tasks.id', ondelete='CASCADE'), nullable=False, unique=True),
        sa.Column('base_priority', sa.Integer, nullable=False, server_default='5', comment='Base priority (1-10)'),
        sa.Column(
            'tenant_tier_weight',
            sa.Integer,
            nullable=False,
            server_default='1',
            comment='Tier weight: 10 (enterprise), 5 (startup), 1 (academic)'
        ),
        sa.Column(
            'sla_urgency_score',
            sa.Integer,
            nullable=False,
            server_default='0',
            comment='SLA urgency: +20 (<24h), +10 (<72h), 0 (else)'
        ),
        sa.Column('queue_position', sa.Integer, comment='Position in queue (lower = higher priority)'),
        sa.Column('estimated_start_time', sa.DateTime(timezone=True), comment='Estimated assignment time'),
        sa.Column(
            'queue_status',
            sa.Enum('queued', 'processing', 'assigned', 'removed', name='queuestatus'),
            server_default='queued',
            nullable=False
        ),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('NOW()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('NOW()'), nullable=False),
        comment='Priority-based task queue: calculated_priority = base_priority + tier_weight + sla_urgency'
    )

    # Add computed column for calculated priority (PostgreSQL generated column)
    op.execute("""
        ALTER TABLE task_queue
        ADD COLUMN calculated_priority INTEGER
        GENERATED ALWAYS AS (base_priority + tenant_tier_weight + sla_urgency_score) STORED
    """)

    # Add indexes for quality_audits
    op.create_index('idx_quality_audits_task_id', 'quality_audits', ['task_id'])
    op.create_index('idx_quality_audits_annotation_id', 'quality_audits', ['annotation_id'])
    op.create_index('idx_quality_audits_type', 'quality_audits', ['audit_type'])
    op.create_index('idx_quality_audits_auditor', 'quality_audits', ['auditor_id'])
    op.create_index('idx_quality_audits_created_at', 'quality_audits', ['created_at'])

    # CRITICAL INDEX: Priority-based task routing (enterprise tasks first, then by SLA urgency)
    op.create_index(
        'idx_task_queue_priority',
        'task_queue',
        [sa.text('calculated_priority DESC'), sa.text('created_at ASC')]
    )
    op.create_index('idx_task_queue_status', 'task_queue', ['queue_status'])
    op.create_index('idx_task_queue_task_id', 'task_queue', ['task_id'])


def downgrade() -> None:
    # Drop indexes first
    op.drop_index('idx_task_queue_task_id', table_name='task_queue')
    op.drop_index('idx_task_queue_status', table_name='task_queue')
    op.drop_index('idx_task_queue_priority', table_name='task_queue')

    op.drop_index('idx_quality_audits_created_at', table_name='quality_audits')
    op.drop_index('idx_quality_audits_auditor', table_name='quality_audits')
    op.drop_index('idx_quality_audits_type', table_name='quality_audits')
    op.drop_index('idx_quality_audits_annotation_id', table_name='quality_audits')
    op.drop_index('idx_quality_audits_task_id', table_name='quality_audits')

    # Drop tables
    op.drop_table('task_queue')
    op.drop_table('quality_audits')

    # Drop custom enums
    op.execute('DROP TYPE IF EXISTS queuestatus')
    op.execute('DROP TYPE IF EXISTS audittype')
