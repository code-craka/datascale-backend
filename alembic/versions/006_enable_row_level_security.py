"""Implement PostgreSQL Row-Level Security for tenant isolation

Revision ID: 006_enable_row_level_security
Revises: 005_create_billing_and_audit
Create Date: 2025-11-03 11:15:00.000000

"""
from alembic import op

# revision identifiers, used by Alembic.
revision = '006'
down_revision = '005'
branch_labels = None
depends_on = None


def upgrade() -> None:
    """
    Enable PostgreSQL Row-Level Security (RLS) for complete tenant isolation.

    CRITICAL: Backend must call set_current_tenant() after authentication to set tenant context.
    Example: SELECT set_current_tenant('tenant-uuid'::uuid);

    RLS ensures data isolation at the database level, even if application code has bugs.
    """

    # Create helper function to set current tenant context
    op.execute("""
        CREATE OR REPLACE FUNCTION set_current_tenant(tenant_uuid UUID)
        RETURNS void AS $$
        BEGIN
            PERFORM set_config('app.current_tenant_id', tenant_uuid::text, false);
        END;
        $$ LANGUAGE plpgsql SECURITY DEFINER;
    """)

    op.execute("""
        COMMENT ON FUNCTION set_current_tenant(UUID) IS
        'Sets the current tenant context for Row-Level Security.
         Must be called after user authentication in every database session.
         Example: SELECT set_current_tenant(''uuid-here''::uuid);'
    """)

    # Create helper function to get current tenant context
    op.execute("""
        CREATE OR REPLACE FUNCTION get_current_tenant()
        RETURNS UUID AS $$
        BEGIN
            RETURN NULLIF(current_setting('app.current_tenant_id', true), '')::uuid;
        EXCEPTION
            WHEN OTHERS THEN
                RETURN NULL;
        END;
        $$ LANGUAGE plpgsql STABLE SECURITY DEFINER;
    """)

    # Enable RLS on all tenant-scoped tables
    tables_with_tenant_id = [
        'projects',
        'tasks',
        'invoices',
        'audit_logs',
    ]

    for table in tables_with_tenant_id:
        # Enable RLS
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")

        # Create policy for tenant isolation
        op.execute(f"""
            CREATE POLICY tenant_isolation_policy ON {table}
            FOR ALL
            TO PUBLIC
            USING (tenant_id = get_current_tenant())
            WITH CHECK (tenant_id = get_current_tenant())
        """)

        # Add comment explaining the policy
        op.execute(f"""
            COMMENT ON POLICY tenant_isolation_policy ON {table} IS
            'Ensures complete tenant isolation: users can only access data belonging to their tenant.
             The backend must call set_current_tenant() after authentication.'
        """)

    # Special handling for annotations (isolated via task -> project -> tenant)
    op.execute("ALTER TABLE annotations ENABLE ROW LEVEL SECURITY")
    op.execute("""
        CREATE POLICY tenant_isolation_policy ON annotations
        FOR ALL
        TO PUBLIC
        USING (
            EXISTS (
                SELECT 1 FROM tasks t
                JOIN projects p ON t.project_id = p.id
                WHERE t.id = annotations.task_id
                AND p.tenant_id = get_current_tenant()
            )
        )
        WITH CHECK (
            EXISTS (
                SELECT 1 FROM tasks t
                JOIN projects p ON t.project_id = p.id
                WHERE t.id = annotations.task_id
                AND p.tenant_id = get_current_tenant()
            )
        )
    """)

    # Special handling for quality_audits (isolated via task -> project -> tenant)
    op.execute("ALTER TABLE quality_audits ENABLE ROW LEVEL SECURITY")
    op.execute("""
        CREATE POLICY tenant_isolation_policy ON quality_audits
        FOR ALL
        TO PUBLIC
        USING (
            EXISTS (
                SELECT 1 FROM tasks t
                JOIN projects p ON t.project_id = p.id
                WHERE t.id = quality_audits.task_id
                AND p.tenant_id = get_current_tenant()
            )
        )
        WITH CHECK (
            EXISTS (
                SELECT 1 FROM tasks t
                JOIN projects p ON t.project_id = p.id
                WHERE t.id = quality_audits.task_id
                AND p.tenant_id = get_current_tenant()
            )
        )
    """)

    # Special handling for task_queue (isolated via task -> project -> tenant)
    op.execute("ALTER TABLE task_queue ENABLE ROW LEVEL SECURITY")
    op.execute("""
        CREATE POLICY tenant_isolation_policy ON task_queue
        FOR ALL
        TO PUBLIC
        USING (
            EXISTS (
                SELECT 1 FROM tasks t
                JOIN projects p ON t.project_id = p.id
                WHERE t.id = task_queue.task_id
                AND p.tenant_id = get_current_tenant()
            )
        )
        WITH CHECK (
            EXISTS (
                SELECT 1 FROM tasks t
                JOIN projects p ON t.project_id = p.id
                WHERE t.id = task_queue.task_id
                AND p.tenant_id = get_current_tenant()
            )
        )
    """)

    # Users table: Allow access to users in the same tenant
    op.execute("ALTER TABLE users ENABLE ROW LEVEL SECURITY")
    op.execute("""
        CREATE POLICY tenant_isolation_policy ON users
        FOR ALL
        TO PUBLIC
        USING (tenant_id = get_current_tenant() OR tenant_id IS NULL)
        WITH CHECK (tenant_id = get_current_tenant() OR tenant_id IS NULL)
    """)

    # Tenants table: Users can only see their own tenant
    op.execute("ALTER TABLE tenants ENABLE ROW LEVEL SECURITY")
    op.execute("""
        CREATE POLICY tenant_isolation_policy ON tenants
        FOR ALL
        TO PUBLIC
        USING (id = get_current_tenant())
        WITH CHECK (id = get_current_tenant())
    """)

    # Add security warning comment
    op.execute("""
        COMMENT ON FUNCTION get_current_tenant() IS
        'Returns the current tenant UUID from session configuration.
         Returns NULL if not set. Used by RLS policies for tenant isolation.'
    """)

    print("\n" + "="*80)
    print("✅ Row-Level Security (RLS) enabled successfully!")
    print("="*80)
    print("\nIMPORTANT: Backend Integration Required")
    print("-" * 80)
    print("1. After user authentication, ALWAYS call:")
    print("   SELECT set_current_tenant('tenant-uuid'::uuid);")
    print("")
    print("2. In FastAPI, use dependency injection:")
    print("   async def set_tenant_context(tenant_id: UUID, db: AsyncSession):")
    print("       await db.execute(text('SELECT set_current_tenant(:tid)'), {'tid': tenant_id})")
    print("")
    print("3. All queries will now automatically filter by tenant_id")
    print("4. Attempts to access other tenant's data will return zero results")
    print("="*80 + "\n")


def downgrade() -> None:
    """
    Disable RLS and remove all policies.
    """

    # List of all tables with RLS enabled
    tables_with_rls = [
        'tenants',
        'users',
        'projects',
        'tasks',
        'annotations',
        'quality_audits',
        'task_queue',
        'invoices',
        'audit_logs',
    ]

    # Drop policies and disable RLS
    for table in tables_with_rls:
        # Drop policy (ignore if doesn't exist)
        op.execute(f"DROP POLICY IF EXISTS tenant_isolation_policy ON {table}")

        # Disable RLS
        op.execute(f"ALTER TABLE {table} DISABLE ROW LEVEL SECURITY")

    # Drop helper functions
    op.execute("DROP FUNCTION IF EXISTS get_current_tenant()")
    op.execute("DROP FUNCTION IF EXISTS set_current_tenant(UUID)")

    print("\n⚠️  Row-Level Security disabled. Tenant isolation is now application-level only.")
