"""Create PostgreSQL functions and triggers for automation

Revision ID: 008_create_functions_and_triggers
Revises: 007_add_performance_indexes
Create Date: 2025-11-03 11:45:00.000000

"""
from alembic import op

# revision identifiers, used by Alembic.
revision = '008'
down_revision = '007'
branch_labels = None
depends_on = None


def upgrade() -> None:
    """
    Create PostgreSQL functions and triggers for automation:
    - Auto-update updated_at timestamp
    - Calculate task priority dynamically
    - Generate annotator performance statistics
    """

    # ============================================================================
    # FUNCTION: Auto-update updated_at timestamp
    # ============================================================================

    op.execute("""
        CREATE OR REPLACE FUNCTION update_updated_at_column()
        RETURNS TRIGGER AS $$
        BEGIN
            NEW.updated_at = NOW();
            RETURN NEW;
        END;
        $$ LANGUAGE plpgsql;
    """)

    op.execute("""
        COMMENT ON FUNCTION update_updated_at_column() IS
        'Automatically updates the updated_at column to NOW() on every UPDATE.
         Applied via triggers to all tables with updated_at columns.'
    """)

    # ============================================================================
    # APPLY updated_at TRIGGER TO ALL RELEVANT TABLES
    # ============================================================================

    tables_with_updated_at = [
        'tenants',
        'users',
        'projects',
        'tasks',
        'annotations',
        'invoices',
        'task_queue'
    ]

    for table in tables_with_updated_at:
        trigger_name = f'update_{table}_updated_at'
        op.execute(f"""
            CREATE TRIGGER {trigger_name}
            BEFORE UPDATE ON {table}
            FOR EACH ROW
            EXECUTE FUNCTION update_updated_at_column();
        """)

    # ============================================================================
    # FUNCTION: Calculate task priority score
    # ============================================================================

    op.execute("""
        CREATE OR REPLACE FUNCTION calculate_task_priority(task_id_param UUID)
        RETURNS INTEGER AS $$
        DECLARE
            priority_score INTEGER := 0;
            base_priority INTEGER := 5;
            tier_weight INTEGER := 1;
            sla_urgency INTEGER := 0;
            task_deadline TIMESTAMPTZ;
            tenant_tier VARCHAR(50);
            hours_until_deadline NUMERIC;
        BEGIN
            -- Get task details with project and tenant info
            SELECT
                t.priority,
                t.deadline,
                tn.tier
            INTO
                base_priority,
                task_deadline,
                tenant_tier
            FROM tasks t
            JOIN projects p ON t.project_id = p.id
            JOIN tenants tn ON p.tenant_id = tn.id
            WHERE t.id = task_id_param;

            -- If task not found, return default priority
            IF NOT FOUND THEN
                RETURN 5;
            END IF;

            -- Calculate tier weight
            tier_weight := CASE tenant_tier
                WHEN 'enterprise' THEN 10
                WHEN 'startup' THEN 5
                WHEN 'academic' THEN 1
                ELSE 1
            END;

            -- Calculate SLA urgency based on deadline proximity
            IF task_deadline IS NOT NULL THEN
                hours_until_deadline := EXTRACT(EPOCH FROM (task_deadline - NOW())) / 3600;

                IF hours_until_deadline < 24 THEN
                    sla_urgency := 20;  -- Critical: <24 hours
                ELSIF hours_until_deadline < 72 THEN
                    sla_urgency := 10;  -- Urgent: <72 hours
                ELSE
                    sla_urgency := 0;   -- Normal
                END IF;
            END IF;

            -- Calculate final priority
            priority_score := base_priority + tier_weight + sla_urgency;

            RETURN priority_score;
        END;
        $$ LANGUAGE plpgsql;
    """)

    op.execute("""
        COMMENT ON FUNCTION calculate_task_priority(UUID) IS
        'Calculates dynamic task priority based on:
         - Base priority (1-10)
         - Tenant tier weight (enterprise: +10, startup: +5, academic: +1)
         - SLA urgency (+20 if <24h, +10 if <72h, 0 otherwise)

         Used for intelligent task routing and queue prioritization.
         Example: SELECT calculate_task_priority(''task-uuid''::uuid);'
    """)

    # ============================================================================
    # FUNCTION: Get annotator performance statistics
    # ============================================================================

    op.execute("""
        CREATE OR REPLACE FUNCTION get_annotator_stats(
            annotator_id UUID,
            days_back INTEGER DEFAULT 30
        )
        RETURNS TABLE (
            tasks_completed BIGINT,
            avg_accuracy NUMERIC,
            avg_time_spent INTEGER,
            total_earnings NUMERIC,
            avg_quality_score NUMERIC
        ) AS $$
        BEGIN
            RETURN QUERY
            SELECT
                COUNT(DISTINCT a.task_id)::BIGINT AS tasks_completed,
                ROUND(AVG(a.confidence_score), 2) AS avg_accuracy,
                ROUND(AVG(a.time_spent))::INTEGER AS avg_time_spent,
                ROUND(COALESCE(SUM(t.paid_to_annotator), 0), 2) AS total_earnings,
                ROUND(AVG(qa.overall_score), 2) AS avg_quality_score
            FROM annotations a
            LEFT JOIN tasks t ON a.task_id = t.id
            LEFT JOIN quality_audits qa ON qa.task_id = t.id AND qa.audit_type = 'automated'
            WHERE a.user_id = annotator_id
            AND a.created_at >= NOW() - (days_back || ' days')::INTERVAL;
        END;
        $$ LANGUAGE plpgsql;
    """)

    op.execute("""
        COMMENT ON FUNCTION get_annotator_stats(UUID, INTEGER) IS
        'Returns comprehensive performance statistics for an annotator:
         - tasks_completed: Total tasks finished
         - avg_accuracy: Average confidence score
         - avg_time_spent: Average time per task (seconds)
         - total_earnings: Total payment received
         - avg_quality_score: Average QA audit score

         Example: SELECT * FROM get_annotator_stats(''user-uuid''::uuid, 30);'
    """)

    # ============================================================================
    # FUNCTION: Update project statistics (tasks completed)
    # ============================================================================

    op.execute("""
        CREATE OR REPLACE FUNCTION update_project_stats()
        RETURNS TRIGGER AS $$
        BEGIN
            -- Update project statistics when task status changes
            IF NEW.status = 'completed' AND OLD.status != 'completed' THEN
                UPDATE projects
                SET completed_tasks = completed_tasks + 1
                WHERE id = NEW.project_id;
            ELSIF NEW.status = 'failed' AND OLD.status != 'failed' THEN
                UPDATE projects
                SET failed_tasks = failed_tasks + 1
                WHERE id = NEW.project_id;
            END IF;

            RETURN NEW;
        END;
        $$ LANGUAGE plpgsql;
    """)

    op.execute("""
        CREATE TRIGGER update_project_stats_trigger
        AFTER UPDATE OF status ON tasks
        FOR EACH ROW
        WHEN (OLD.status IS DISTINCT FROM NEW.status)
        EXECUTE FUNCTION update_project_stats();
    """)

    op.execute("""
        COMMENT ON FUNCTION update_project_stats() IS
        'Automatically updates project task counters when task status changes.
         Increments completed_tasks or failed_tasks based on new status.'
    """)

    # ============================================================================
    # FUNCTION: Validate task assignment
    # ============================================================================

    op.execute("""
        CREATE OR REPLACE FUNCTION validate_task_assignment()
        RETURNS TRIGGER AS $$
        DECLARE
            annotator_active_tasks INTEGER;
            max_concurrent_tasks INTEGER := 5;
        BEGIN
            -- Only validate when assigning to a new user
            IF NEW.assigned_to IS NOT NULL AND (OLD.assigned_to IS NULL OR OLD.assigned_to != NEW.assigned_to) THEN
                -- Count active tasks for this annotator
                SELECT COUNT(*)
                INTO annotator_active_tasks
                FROM tasks
                WHERE assigned_to = NEW.assigned_to
                AND status IN ('pending', 'in_progress');

                -- Check if annotator has capacity
                IF annotator_active_tasks >= max_concurrent_tasks THEN
                    RAISE EXCEPTION 'Annotator already has % active tasks (max: %)',
                        annotator_active_tasks, max_concurrent_tasks;
                END IF;
            END IF;

            RETURN NEW;
        END;
        $$ LANGUAGE plpgsql;
    """)

    op.execute("""
        CREATE TRIGGER validate_task_assignment_trigger
        BEFORE INSERT OR UPDATE OF assigned_to ON tasks
        FOR EACH ROW
        EXECUTE FUNCTION validate_task_assignment();
    """)

    op.execute("""
        COMMENT ON FUNCTION validate_task_assignment() IS
        'Validates task assignment to prevent overloading annotators.
         Raises exception if annotator already has 5 active tasks.
         Can be adjusted by modifying max_concurrent_tasks variable.'
    """)

    # ============================================================================
    # FUNCTION: Generate invoice number
    # ============================================================================

    op.execute("""
        CREATE OR REPLACE FUNCTION generate_invoice_number()
        RETURNS TRIGGER AS $$
        DECLARE
            next_number INTEGER;
            year_part VARCHAR(4);
            invoice_num VARCHAR(50);
        BEGIN
            -- If invoice_number is already set, don't override
            IF NEW.invoice_number IS NOT NULL THEN
                RETURN NEW;
            END IF;

            -- Get current year
            year_part := TO_CHAR(NOW(), 'YYYY');

            -- Get next invoice number for this year
            SELECT COALESCE(MAX(
                CAST(SUBSTRING(invoice_number FROM '\\d+$') AS INTEGER)
            ), 0) + 1
            INTO next_number
            FROM invoices
            WHERE invoice_number LIKE 'INV-' || year_part || '-%';

            -- Generate invoice number: INV-YYYY-NNNN
            invoice_num := 'INV-' || year_part || '-' || LPAD(next_number::TEXT, 4, '0');

            NEW.invoice_number := invoice_num;

            RETURN NEW;
        END;
        $$ LANGUAGE plpgsql;
    """)

    op.execute("""
        CREATE TRIGGER generate_invoice_number_trigger
        BEFORE INSERT ON invoices
        FOR EACH ROW
        EXECUTE FUNCTION generate_invoice_number();
    """)

    op.execute("""
        COMMENT ON FUNCTION generate_invoice_number() IS
        'Automatically generates sequential invoice numbers in format INV-YYYY-NNNN.
         Only generates if invoice_number is not already set.
         Example: INV-2025-0001, INV-2025-0002, etc.'
    """)

    print("\n" + "="*80)
    print("✅ Database functions and triggers created successfully!")
    print("="*80)
    print("\nFunctions Created:")
    print("-" * 80)
    print("1. update_updated_at_column()")
    print("   → Auto-updates updated_at on every UPDATE")
    print("")
    print("2. calculate_task_priority(task_id UUID)")
    print("   → Calculates dynamic priority based on tier + SLA + base priority")
    print("")
    print("3. get_annotator_stats(annotator_id UUID, days_back INT)")
    print("   → Returns performance statistics for annotators")
    print("")
    print("4. update_project_stats()")
    print("   → Auto-updates project task counters on status change")
    print("")
    print("5. validate_task_assignment()")
    print("   → Prevents assigning >5 tasks to an annotator")
    print("")
    print("6. generate_invoice_number()")
    print("   → Auto-generates sequential invoice numbers (INV-YYYY-NNNN)")
    print("")
    print("Triggers Applied:")
    print("-" * 80)
    print("• updated_at triggers: 7 tables (auto-timestamp update)")
    print("• Project stats trigger: Auto-increment task counters")
    print("• Task assignment validation: Enforce max 5 concurrent tasks")
    print("• Invoice number generation: Sequential numbering")
    print("="*80 + "\n")


def downgrade() -> None:
    """
    Drop all functions and triggers.
    """

    # Drop triggers first
    tables_with_updated_at = [
        'tenants', 'users', 'projects', 'tasks',
        'annotations', 'invoices', 'task_queue'
    ]

    for table in tables_with_updated_at:
        trigger_name = f'update_{table}_updated_at'
        op.execute(f"DROP TRIGGER IF EXISTS {trigger_name} ON {table}")

    op.execute("DROP TRIGGER IF EXISTS update_project_stats_trigger ON tasks")
    op.execute("DROP TRIGGER IF EXISTS validate_task_assignment_trigger ON tasks")
    op.execute("DROP TRIGGER IF EXISTS generate_invoice_number_trigger ON invoices")

    # Drop functions
    op.execute("DROP FUNCTION IF EXISTS generate_invoice_number()")
    op.execute("DROP FUNCTION IF EXISTS validate_task_assignment()")
    op.execute("DROP FUNCTION IF EXISTS update_project_stats()")
    op.execute("DROP FUNCTION IF EXISTS get_annotator_stats(UUID, INTEGER)")
    op.execute("DROP FUNCTION IF EXISTS calculate_task_priority(UUID)")
    op.execute("DROP FUNCTION IF EXISTS update_updated_at_column()")

    print("\n⚠️  Database functions and triggers removed.")
