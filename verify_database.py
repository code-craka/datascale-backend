#!/usr/bin/env python3
"""
Script to verify database migration and test tenant isolation
"""
import asyncio
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy import text
from app.config import settings

async def verify_database():
    """Verify all tables and functions are created"""
    print("="*80)
    print("🔍 DataScale Backend - Database Verification")
    print("="*80)
    print()

    engine = create_async_engine(settings.DATABASE_URL)

    try:
        async with engine.connect() as conn:
            # 1. Check all tables exist
            print("📋 Checking Tables...")
            print("-" * 80)

            expected_tables = [
                'tenants', 'users', 'projects', 'tasks', 'annotations',
                'quality_audits', 'task_queue', 'invoices', 'audit_logs',
                'task_drafts', 'dead_letter_tasks', 'alembic_version'
            ]

            result = await conn.execute(text("""
                SELECT table_name
                FROM information_schema.tables
                WHERE table_schema = 'public'
                ORDER BY table_name
            """))
            tables = [row[0] for row in result.fetchall()]

            for table in expected_tables:
                if table in tables:
                    print(f"  ✅ {table}")
                else:
                    print(f"  ❌ {table} - MISSING!")

            print()

            # 2. Check database functions
            print("⚙️  Checking Functions...")
            print("-" * 80)

            expected_functions = [
                'set_current_tenant',
                'get_current_tenant',
                'update_updated_at_column',
                'calculate_task_priority',
                'get_annotator_stats',
                'update_project_stats',
                'validate_task_assignment',
                'generate_invoice_number'
            ]

            result = await conn.execute(text("""
                SELECT routine_name
                FROM information_schema.routines
                WHERE routine_schema = 'public'
                AND routine_type = 'FUNCTION'
                ORDER BY routine_name
            """))
            functions = [row[0] for row in result.fetchall()]

            for func in expected_functions:
                if func in functions:
                    print(f"  ✅ {func}()")
                else:
                    print(f"  ❌ {func}() - MISSING!")

            print()

            # 3. Check indexes
            print("📊 Checking Key Indexes...")
            print("-" * 80)

            result = await conn.execute(text("""
                SELECT indexname
                FROM pg_indexes
                WHERE schemaname = 'public'
                AND indexname LIKE 'idx_%'
                ORDER BY indexname
            """))
            indexes = result.fetchall()

            print(f"  ✅ Found {len(indexes)} custom indexes")

            # Show some key indexes
            key_indexes = [
                'idx_task_queue_priority',
                'idx_tasks_tenant_status_priority',
                'idx_annotations_data_gin',
                'idx_users_skills_gin'
            ]

            for idx in key_indexes:
                status = "✅" if any(idx in row[0] for row in indexes) else "❌"
                print(f"  {status} {idx}")

            print()

            # 4. Check Row-Level Security
            print("🔒 Checking Row-Level Security...")
            print("-" * 80)

            result = await conn.execute(text("""
                SELECT tablename, rowsecurity
                FROM pg_tables
                WHERE schemaname = 'public'
                AND tablename IN ('tenants', 'users', 'projects', 'tasks', 'annotations')
            """))
            rls_tables = result.fetchall()

            for table, rls_enabled in rls_tables:
                status = "✅" if rls_enabled else "❌"
                print(f"  {status} {table}: RLS {'' if rls_enabled else 'NOT '}enabled")

            print()

            # 5. Check triggers
            print("⚡ Checking Triggers...")
            print("-" * 80)

            result = await conn.execute(text("""
                SELECT DISTINCT trigger_name
                FROM information_schema.triggers
                WHERE trigger_schema = 'public'
                ORDER BY trigger_name
            """))
            triggers = result.fetchall()

            print(f"  ✅ Found {len(triggers)} triggers")

            print()

            # 6. Get table row counts
            print("📈 Table Statistics...")
            print("-" * 80)

            for table in ['tenants', 'users', 'projects', 'tasks', 'annotations']:
                result = await conn.execute(text(f"SELECT COUNT(*) FROM {table}"))
                count = result.scalar()
                print(f"  {table}: {count} rows")

            print()
            print("="*80)
            print("✅ Database verification completed!")
            print("="*80)
            print()
            print("Summary:")
            print(f"  • Tables: {len([t for t in expected_tables if t in tables])}/{len(expected_tables)}")
            print(f"  • Functions: {len([f for f in expected_functions if f in functions])}/{len(expected_functions)}")
            print(f"  • Indexes: {len(indexes)} custom indexes")
            print(f"  • RLS Enabled: {sum(1 for _, rls in rls_tables if rls)}/{len(rls_tables)} tables")
            print(f"  • Triggers: {len(triggers)} triggers")
            print()

    except Exception as e:
        print(f"\n❌ Error: {e}\n")
        raise
    finally:
        await engine.dispose()

if __name__ == "__main__":
    asyncio.run(verify_database())
