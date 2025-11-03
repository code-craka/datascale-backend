---
description: Create a new database migration for Neon PostgreSQL
tags: [database, migration, alembic, neon]
---

Create a new Alembic migration for the Neon PostgreSQL database.

**Steps:**
1. Review the Neon database operations skill at `.claude/skills/neon-database-operations.md`
2. Ensure your model changes are in `app/models/`
3. Create migration with autogenerate:
   ```bash
   alembic revision --autogenerate -m "descriptive_message"
   ```
4. Review generated migration file in `alembic/versions/`
5. Verify migration SQL is correct
6. Apply migration:
   ```bash
   alembic upgrade head
   ```

**Important Notes:**
- Always use `postgresql+asyncpg://` driver
- Include indexes for tenant_id columns
- Add GIN indexes for JSONB columns
- Use proper foreign key constraints
- Test rollback with `alembic downgrade -1`

**Common Migration Patterns:**
- Adding JSONB column: `sa.Column('data', JSONB, nullable=True)`
- Adding index: `op.create_index('idx_name', 'table', ['column'])`
- Adding GIN index: `op.create_index('idx_name', 'table', ['jsonb_col'], postgresql_using='gin')`
