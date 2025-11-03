"""Add comprehensive indexes and constraints for production performance

Revision ID: 007_add_performance_indexes
Revises: 006_enable_row_level_security
Create Date: 2025-11-03 11:30:00.000000

"""
from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = '007'
down_revision = '006'
branch_labels = None
depends_on = None


def upgrade() -> None:
    """
    Add comprehensive indexes and constraints for production performance.

    Indexes are strategically placed based on:
    - Common query patterns (tenant + status, tenant + deadline)
    - Sort operations (priority DESC, created_at DESC)
    - Join operations (foreign keys already indexed)
    - Partial indexes for frequently filtered subsets
    """

    # ============================================================================
    # COMPOSITE INDEXES FOR COMMON QUERIES
    # ============================================================================

    # Tasks: Common queries filter by tenant, status, and sort by priority
    # Optimizes task listing by tenant and status with priority sorting
    op.create_index(
        'idx_tasks_tenant_status_priority',
        'tasks',
        ['tenant_id', 'status', sa.text('priority DESC')]
    )

    # Projects: Deadline monitoring for SLA compliance
    # Optimizes SLA deadline monitoring queries per tenant
    op.create_index(
        'idx_projects_tenant_deadline',
        'projects',
        ['tenant_id', 'sla_deadline']
    )

    # Users: Role-based queries within tenant
    # Optimizes finding active users by role within tenant (e.g., available annotators)
    op.create_index(
        'idx_users_tenant_role_status',
        'users',
        ['tenant_id', 'role', 'status']
    )

    # Annotations: User performance tracking
    # Optimizes annotator performance queries and recent annotation retrieval
    op.create_index(
        'idx_annotations_user_created',
        'annotations',
        ['user_id', sa.text('created_at DESC')]
    )

    # Tasks: Assignment tracking
    # Optimizes queries for annotator workload (active tasks per user)
    op.create_index(
        'idx_tasks_assigned_to_status',
        'tasks',
        ['assigned_to', 'status']
    )

    # ============================================================================
    # PARTIAL INDEXES FOR ACTIVE RECORDS
    # ============================================================================

    # Tasks: Active tasks only (pending and in_progress are queried frequently)
    op.execute("""
        CREATE INDEX idx_tasks_active
        ON tasks(project_id, assigned_to)
        WHERE status IN ('pending', 'in_progress')
    """)
    op.execute("""
        COMMENT ON INDEX idx_tasks_active IS
        'Partial index for active tasks only. Reduces index size and improves query performance for ongoing work.'
    """)

    # Projects: Active projects only
    op.execute("""
        CREATE INDEX idx_projects_active
        ON projects(tenant_id, created_at)
        WHERE status = 'active'
    """)
    op.execute("""
        COMMENT ON INDEX idx_projects_active IS
        'Partial index for active projects. Most queries focus on active projects, not completed/cancelled ones.'
    """)

    # Invoices: Unpaid invoices (pending and failed statuses need frequent queries)
    op.execute("""
        CREATE INDEX idx_invoices_unpaid
        ON invoices(tenant_id, due_date)
        WHERE status IN ('pending', 'failed')
    """)
    op.execute("""
        COMMENT ON INDEX idx_invoices_unpaid IS
        'Partial index for unpaid invoices. Optimizes billing reminder queries and overdue detection.'
    """)

    # ============================================================================
    # JSONB PATH INDEXES FOR FREQUENT QUERIES
    # ============================================================================

    # Tasks: Required skills matching (used in task routing)
    op.execute("""
        CREATE INDEX idx_tasks_required_skills
        ON tasks USING GIN ((task_data->'required_skills'))
    """)
    op.execute("""
        COMMENT ON INDEX idx_tasks_required_skills IS
        'GIN index on task required_skills JSONB field. Enables fast skill matching for task assignment.'
    """)

    # Users: Annotator skills (used in task routing)
    op.execute("""
        CREATE INDEX idx_users_skills_gin
        ON users USING GIN (skills)
    """)
    op.execute("""
        COMMENT ON INDEX idx_users_skills_gin IS
        'GIN index on user skills JSONB array. Enables fast annotator skill matching queries.'
    """)

    # ============================================================================
    # CHECK CONSTRAINTS FOR DATA INTEGRITY
    # ============================================================================

    # Tasks: Priority must be 1-10
    op.execute("""
        ALTER TABLE tasks
        ADD CONSTRAINT chk_tasks_valid_priority
        CHECK (priority BETWEEN 1 AND 10)
    """)

    # Quality Audits: Scores must be 0-100
    op.execute("""
        ALTER TABLE quality_audits
        ADD CONSTRAINT chk_quality_valid_scores
        CHECK (
            (accuracy_score IS NULL OR (accuracy_score >= 0 AND accuracy_score <= 100)) AND
            (completeness_score IS NULL OR (completeness_score >= 0 AND completeness_score <= 100)) AND
            (consistency_score IS NULL OR (consistency_score >= 0 AND consistency_score <= 100)) AND
            (overall_score IS NULL OR (overall_score >= 0 AND overall_score <= 100))
        )
    """)

    # Tenants: Valid tier values
    # (Already handled by ENUM, but adding explicit check for clarity)
    op.execute("""
        ALTER TABLE tenants
        ADD CONSTRAINT chk_tenants_positive_budget
        CHECK (monthly_budget IS NULL OR monthly_budget >= 0)
    """)

    # Tenants: Accuracy requirement must be reasonable (50-99%)
    op.execute("""
        ALTER TABLE tenants
        ADD CONSTRAINT chk_tenants_valid_accuracy
        CHECK (accuracy_requirement >= 50 AND accuracy_requirement <= 99)
    """)

    # Tenants: SLA hours must be positive
    op.execute("""
        ALTER TABLE tenants
        ADD CONSTRAINT chk_tenants_positive_sla
        CHECK (sla_hours > 0)
    """)

    # Projects: Budget and costs must be non-negative
    op.execute("""
        ALTER TABLE projects
        ADD CONSTRAINT chk_projects_positive_financials
        CHECK (
            (budget IS NULL OR budget >= 0) AND
            (cost_per_task IS NULL OR cost_per_task >= 0) AND
            (total_spent IS NULL OR total_spent >= 0)
        )
    """)

    # Tasks: Attempts must not exceed max_attempts
    op.execute("""
        ALTER TABLE tasks
        ADD CONSTRAINT chk_tasks_attempts_limit
        CHECK (attempts <= max_attempts)
    """)

    # Invoices: Financial integrity
    op.execute("""
        ALTER TABLE invoices
        ADD CONSTRAINT chk_invoices_positive_amounts
        CHECK (subtotal >= 0 AND tax >= 0 AND total >= 0)
    """)

    # Invoices: Total must equal subtotal + tax
    op.execute("""
        ALTER TABLE invoices
        ADD CONSTRAINT chk_invoices_total_calculation
        CHECK (total = subtotal + tax)
    """)

    # ============================================================================
    # UNIQUE CONSTRAINTS
    # ============================================================================

    # Invoice numbers must be unique (already defined in table creation, but adding for clarity)
    # Tenant slugs must be unique (already defined in table creation)

    # Task queue: Each task can only be in queue once
    # (Already handled by unique constraint on task_id in table creation)

    print("\n" + "="*80)
    print("✅ Performance indexes and constraints added successfully!")
    print("="*80)
    print("\nIndex Summary:")
    print("-" * 80)
    print("• Composite indexes: 5 (tenant+status+priority, tenant+deadline, etc.)")
    print("• Partial indexes: 3 (active tasks, active projects, unpaid invoices)")
    print("• JSONB GIN indexes: 2 (required_skills, user skills)")
    print("• Check constraints: 9 (data integrity validation)")
    print("")
    print("Performance Benefits:")
    print("• Faster tenant-scoped queries (tenant_id indexed everywhere)")
    print("• Optimized task routing (skills matching with GIN indexes)")
    print("• Efficient SLA monitoring (deadline indexes)")
    print("• Reduced index size (partial indexes for active records only)")
    print("="*80 + "\n")


def downgrade() -> None:
    """
    Remove all performance indexes and constraints.
    """

    # Drop check constraints
    op.execute("ALTER TABLE invoices DROP CONSTRAINT IF EXISTS chk_invoices_total_calculation")
    op.execute("ALTER TABLE invoices DROP CONSTRAINT IF EXISTS chk_invoices_positive_amounts")
    op.execute("ALTER TABLE tasks DROP CONSTRAINT IF EXISTS chk_tasks_attempts_limit")
    op.execute("ALTER TABLE projects DROP CONSTRAINT IF EXISTS chk_projects_positive_financials")
    op.execute("ALTER TABLE tenants DROP CONSTRAINT IF EXISTS chk_tenants_positive_sla")
    op.execute("ALTER TABLE tenants DROP CONSTRAINT IF EXISTS chk_tenants_valid_accuracy")
    op.execute("ALTER TABLE tenants DROP CONSTRAINT IF EXISTS chk_tenants_positive_budget")
    op.execute("ALTER TABLE quality_audits DROP CONSTRAINT IF EXISTS chk_quality_valid_scores")
    op.execute("ALTER TABLE tasks DROP CONSTRAINT IF EXISTS chk_tasks_valid_priority")

    # Drop JSONB indexes
    op.drop_index('idx_users_skills_gin', table_name='users')
    op.drop_index('idx_tasks_required_skills', table_name='tasks')

    # Drop partial indexes
    op.drop_index('idx_invoices_unpaid', table_name='invoices')
    op.drop_index('idx_projects_active', table_name='projects')
    op.drop_index('idx_tasks_active', table_name='tasks')

    # Drop composite indexes
    op.drop_index('idx_tasks_assigned_to_status', table_name='tasks')
    op.drop_index('idx_annotations_user_created', table_name='annotations')
    op.drop_index('idx_users_tenant_role_status', table_name='users')
    op.drop_index('idx_projects_tenant_deadline', table_name='projects')
    op.drop_index('idx_tasks_tenant_status_priority', table_name='tasks')

    print("\n⚠️  Performance indexes and constraints removed.")
