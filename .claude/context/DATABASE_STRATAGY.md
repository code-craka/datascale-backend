## DATABASE MIGRATION STRATAGY

**Database Migration Sequence Prompts for Backend
🗄️ Migration Implementation Strategy
Migration 1: Core Multi-Tenant Foundation**



Create the foundational database migration for multi-tenant infrastructure.

Task: Create Alembic migration in alembic/versions/001_create_tenants_and_users.py

Requirements:
1. Create 'tenants' table with:
   - id (UUID, primary key, default gen_random_uuid())
   - name (VARCHAR 255, not null)
   - slug (VARCHAR 100, unique, not null)
   - tier (VARCHAR 50, CHECK constraint: 'academic'|'startup'|'enterprise')
   - subscription_status (VARCHAR 50, default 'trial')
   - subscription_started_at, subscription_ends_at (TIMESTAMPTZ)
   - monthly_budget (DECIMAL 10,2)
   - accuracy_requirement (INTEGER, default 85)
   - sla_hours (INTEGER, default 168)
   - max_concurrent_projects (INTEGER, default 3)
   - billing_email (VARCHAR 255)
   - stripe_customer_id (VARCHAR 255)
   - settings (JSONB, default '{}')
   - created_at, updated_at (TIMESTAMPTZ, default NOW())
   - deleted_at (TIMESTAMPTZ, nullable for soft delete)

2. Create 'users' table with:
   - id (UUID, primary key)
   - tenant_id (UUID, FK to tenants, ON DELETE CASCADE)
   - email (VARCHAR 255, unique, not null)
   - password_hash (VARCHAR 255, not null)
   - role (VARCHAR 50, CHECK: 'client_admin'|'client_user'|'annotator'|'reviewer'|'admin')
   - status (VARCHAR 50, default 'active')
   - first_name, last_name (VARCHAR 100)
   - avatar_url (TEXT)
   - skills (JSONB, default '[]') -- for annotators
   - clearance_level (VARCHAR 50)
   - hourly_rate (DECIMAL 8,2)
   - rating (DECIMAL 3,2, default 0)
   - tasks_completed (INTEGER, default 0)
   - accuracy_score (DECIMAL 5,2, default 0)
   - email_verified_at, last_login_at (TIMESTAMPTZ)
   - created_at, updated_at (TIMESTAMPTZ, default NOW())

3. Add indexes:
   - users(tenant_id, role)
   - users(email)
   - tenants(slug)
   - tenants(tier)

4. Add comments explaining the multi-tenant design

Use Alembic's op.create_table() and follow existing migration patterns.
Ensure all TIMESTAMPTZ columns use server_default=text("NOW()")

```

---

### **Migration 2: Projects and Tasks Core**

**Prompt for Claude Code:**
```

Create the projects and tasks tables for annotation workflow.

Task: Create alembic/versions/002_create_projects_and_tasks.py

Requirements:
1. Create 'projects' table:
   - id (UUID, PK)
   - tenant_id (UUID, FK tenants, NOT NULL, ON DELETE CASCADE)
   - name (VARCHAR 255, not null)
   - description (TEXT)
   - project_type (VARCHAR 100, not null)
   - accuracy_requirement (INTEGER, not null)
   - sla_deadline (TIMESTAMPTZ, not null)
   - total_tasks, completed_tasks, failed_tasks (INTEGER, default 0)
   - budget, cost_per_task, total_spent (DECIMAL)
   - status (VARCHAR 50, default 'draft', CHECK: 'draft'|'active'|'paused'|'completed'|'cancelled')
   - guidelines, task_config (JSONB, default '{}')
   - created_by (UUID, FK users)
   - created_at, updated_at (TIMESTAMPTZ)
   - CONSTRAINT tenant_isolation CHECK (tenant_id IS NOT NULL)

2. Create 'tasks' table:
   - id (UUID, PK)
   - project_id (UUID, FK projects, ON DELETE CASCADE)
   - tenant_id (UUID, FK tenants, ON DELETE CASCADE)
   - task_data (JSONB, not null) -- input data
   - task_type (VARCHAR 100, not null)
   - priority (INTEGER, default 5, CHECK: 1-10)
   - assigned_to (UUID, FK users, nullable)
   - assigned_at (TIMESTAMPTZ)
   - review_stage (VARCHAR 50, default 'pending', CHECK: 'pending'|'annotating'|'peer_review'|'expert_review'|'consensus'|'approved'|'rejected')
   - quality_score (DECIMAL 5,2)
   - status (VARCHAR 50, default 'pending')
   - attempts (INTEGER, default 0)
   - max_attempts (INTEGER, default 3)
   - estimated_duration (INTEGER) -- minutes
   - started_at, completed_at, deadline (TIMESTAMPTZ)
   - cost, paid_to_annotator (DECIMAL 8,4)
   - created_at, updated_at (TIMESTAMPTZ)

3. Add indexes:
   - projects(tenant_id, status)
   - tasks(project_id, status)
   - tasks(assigned_to, status)
   - tasks(tenant_id, review_stage)
   - tasks(deadline) -- for SLA monitoring

4. Add JSONB GIN indexes:
   - CREATE INDEX idx_tasks_task_data_gin ON tasks USING GIN (task_data);

```

---

### **Migration 3: Annotations with JSONB Storage**

**Prompt for Claude Code:**
```

Create annotations table using PostgreSQL JSONB for flexible schema.

Task: Create alembic/versions/003_create_annotations.py

Requirements:
1. Create 'annotations' table:
   - id (UUID, PK)
   - task_id (UUID, FK tasks, ON DELETE CASCADE)
   - user_id (UUID, FK users)
   - annotation_data (JSONB, not null) -- Full annotation with bboxes, polygons, etc.
   - annotation_type (VARCHAR 100) -- 'bounding_box', 'polygon', 'segmentation', 'classification'
   - confidence_score (DECIMAL 5,2)
   - time_spent (INTEGER) -- seconds
   - reviewed_by (UUID, FK users, nullable)
   - review_status (VARCHAR 50)
   - review_notes (TEXT)
   - created_at, updated_at (TIMESTAMPTZ)

2. Add JSONB GIN index for fast queries:
   - CREATE INDEX idx_annotations_data_gin ON annotations USING GIN (annotation_data);

3. Add regular indexes:
   - annotations(task_id)
   - annotations(user_id)
   - annotations(created_at DESC)

4. Add sample JSONB structure as comment:
   /*
   annotation_data example:
   {
     "type": "bounding_box",
     "annotations": [
       {
         "id": "uuid",
         "label": "car",
         "bbox": {"x": 100, "y": 150, "width": 200, "height": 150},
         "confidence": 0.95,
         "attributes": {"color": "red", "occluded": false}
       }
     ],
     "image": {
       "url": "s3://bucket/image.jpg",
       "width": 1920,
       "height": 1080
     },
     "version": 1,
     "time_spent_seconds": 145
   }
   */

```

---

### **Migration 4: Quality Control Pipeline**

**Prompt for Claude Code:**
```

Create quality assurance and task queue tables.

Task: Create alembic/versions/004_create_quality_and_queue.py

Requirements:
1. Create 'quality_audits' table:
   - id (UUID, PK)
   - task_id (UUID, FK tasks, ON DELETE CASCADE)
   - annotation_id (UUID, FK annotations, nullable)
   - audit_type (VARCHAR 50, CHECK: 'automated'|'peer_review'|'expert_review'|'consensus')
   - auditor_id (UUID, FK users, nullable)
   - accuracy_score, completeness_score, consistency_score, overall_score (DECIMAL 5,2)
   - passed (BOOLEAN)
   - issues (JSONB, default '[]')
   - feedback (TEXT)
   - created_at (TIMESTAMPTZ, default NOW())

2. Create 'task_queue' table:
   - id (UUID, PK)
   - task_id (UUID, FK tasks, ON DELETE CASCADE)
   - base_priority (INTEGER)
   - tenant_tier_weight (INTEGER) -- 10 for enterprise, 5 for startup, 1 for academic
   - sla_urgency_score (INTEGER) -- Based on deadline proximity
   - calculated_priority (INTEGER GENERATED ALWAYS AS (base_priority + tenant_tier_weight + sla_urgency_score) STORED)
   - queue_position (INTEGER)
   - estimated_start_time (TIMESTAMPTZ)
   - queue_status (VARCHAR 50, default 'queued')
   - created_at (TIMESTAMPTZ, default NOW())

3. Add indexes:
   - quality_audits(task_id)
   - quality_audits(annotation_id)
   - task_queue(calculated_priority DESC, created_at ASC) -- CRITICAL for priority routing
   - task_queue(queue_status)

```

---

### **Migration 5: Billing and Audit Logs**

**Prompt for Claude Code:**
```

Create invoicing and audit logging tables.

Task: Create alembic/versions/005_create_billing_and_audit.py

Requirements:
1. Create 'invoices' table:
   - id (UUID, PK)
   - tenant_id (UUID, FK tenants, ON DELETE CASCADE)
   - invoice_number (VARCHAR 50, unique, not null)
   - subtotal, tax, total (DECIMAL 10,2, not null)
   - status (VARCHAR 50, default 'pending', CHECK: 'pending'|'paid'|'failed'|'refunded')
   - stripe_invoice_id (VARCHAR 255)
   - paid_at (TIMESTAMPTZ)
   - billing_period_start, billing_period_end (DATE, not null)
   - line_items (JSONB, default '[]')
   - created_at, updated_at (TIMESTAMPTZ)

2. Create 'audit_logs' table:
   - id (UUID, PK)
   - tenant_id (UUID, FK tenants, nullable)
   - user_id (UUID, FK users, nullable)
   - action (VARCHAR 100, not null)
   - resource_type (VARCHAR 100)
   - resource_id (UUID)
   - old_values, new_values, metadata (JSONB)
   - ip_address (INET)
   - user_agent (TEXT)
   - created_at (TIMESTAMPTZ, default NOW())

3. Add indexes:
   - invoices(tenant_id, status)
   - invoices(invoice_number)
   - invoices(billing_period_start, billing_period_end)
   - audit_logs(tenant_id, created_at DESC)
   - audit_logs(user_id, created_at DESC)
   - audit_logs(resource_type, resource_id)

4. Add partitioning hint for audit_logs:
   -- COMMENT: Consider partitioning by created_at monthly for large-scale deployments

```

---

### **Migration 6: Row-Level Security (RLS) Setup**

**Prompt for Claude Code:**
```

Implement PostgreSQL Row-Level Security for complete tenant isolation.

Task: Create alembic/versions/006_enable_row_level_security.py

Requirements:
1. Enable RLS on all tenant-scoped tables:
   - ALTER TABLE projects ENABLE ROW LEVEL SECURITY;
   - ALTER TABLE tasks ENABLE ROW LEVEL SECURITY;
   - ALTER TABLE annotations ENABLE ROW LEVEL SECURITY;
   - ALTER TABLE quality_audits ENABLE ROW LEVEL SECURITY;
   - ALTER TABLE task_queue ENABLE ROW LEVEL SECURITY;
   - ALTER TABLE invoices ENABLE ROW LEVEL SECURITY;
   - ALTER TABLE audit_logs ENABLE ROW LEVEL SECURITY;

2. Create RLS policies for projects table:
   CREATE POLICY tenant_isolation_policy ON projects
   FOR ALL
   TO PUBLIC
   USING (tenant_id = current_setting('app.current_tenant_id')::uuid);

3. Repeat similar policies for other tables with tenant_id

4. Create helper function:
   CREATE OR REPLACE FUNCTION set_current_tenant(tenant_uuid UUID)
   RETURNS void AS $$
   BEGIN
     PERFORM set_config('app.current_tenant_id', tenant_uuid::text, false);
   END;
   $$ LANGUAGE plpgsql SECURITY DEFINER;

5. Add migration note:
   -- IMPORTANT: Backend must call set_current_tenant() after authentication
   -- Example: SELECT set_current_tenant('uuid-here'::uuid);

6. Implement downgrade that disables RLS:
   def downgrade():
       op.execute("ALTER TABLE projects DISABLE ROW LEVEL SECURITY")
       # ... repeat for all tables

```

---

### **Migration 7: Performance Indexes and Constraints**

**Prompt for Claude Code:**
```

Add comprehensive indexes and constraints for production performance.

Task: Create alembic/versions/007_add_performance_indexes.py

Requirements:
1. Add composite indexes for common queries:
   - CREATE INDEX idx_tasks_tenant_status_priority ON tasks(tenant_id, status, priority DESC);
   - CREATE INDEX idx_projects_tenant_deadline ON projects(tenant_id, sla_deadline);
   - CREATE INDEX idx_users_tenant_role_status ON users(tenant_id, role, status);
   - CREATE INDEX idx_annotations_user_created ON annotations(user_id, created_at DESC);

2. Add partial indexes for active records:
   - CREATE INDEX idx_tasks_active ON tasks(project_id, assigned_to) WHERE status IN ('pending', 'in_progress');
   - CREATE INDEX idx_projects_active ON projects(tenant_id) WHERE status = 'active';

3. Add JSONB path indexes for frequent queries:
   - CREATE INDEX idx_tasks_required_skills ON tasks USING GIN ((task_data->'required_skills'));
   - CREATE INDEX idx_users_skills ON users USING GIN (skills);

4. Add check constraints:
   - ALTER TABLE tasks ADD CONSTRAINT valid_priority CHECK (priority BETWEEN 1 AND 10);
   - ALTER TABLE quality_audits ADD CONSTRAINT valid_score CHECK (overall_score BETWEEN 0 AND 100);
   - ALTER TABLE tenants ADD CONSTRAINT valid_tier CHECK (tier IN ('academic', 'startup', 'enterprise'));

5. Add unique constraints:
   - ALTER TABLE invoices ADD CONSTRAINT unique_invoice_number UNIQUE (invoice_number);
   - ALTER TABLE tenants ADD CONSTRAINT unique_slug UNIQUE (slug);

Include comments explaining which queries each index optimizes.

```

---

### **Migration 8: Database Functions and Triggers**

**Prompt for Claude Code:**
```

Create PostgreSQL functions and triggers for automation.

Task: Create alembic/versions/008_create_functions_and_triggers.py

Requirements:
1. Create updated_at trigger function:
   CREATE OR REPLACE FUNCTION update_updated_at_column()
   RETURNS TRIGGER AS $$
   BEGIN
     NEW.updated_at = NOW();
     RETURN NEW;
   END;
   $$ LANGUAGE plpgsql;

2. Apply trigger to all tables with updated_at:
   CREATE TRIGGER update_tenants_updated_at
     BEFORE UPDATE ON tenants
     FOR EACH ROW
     EXECUTE FUNCTION update_updated_at_column();

   -- Repeat for: users, projects, tasks, annotations, invoices

3. Create function to calculate task priority:
   CREATE OR REPLACE FUNCTION calculate_task_priority(
     task_id_param UUID
   ) RETURNS INTEGER AS $$
   DECLARE
     priority_score INTEGER;
     tier_weight INTEGER;
     sla_urgency INTEGER;
   BEGIN
     -- Implementation logic here
     -- Get task, project, tenant info
     -- Calculate weighted score
     RETURN priority_score;
   END;
   $$ LANGUAGE plpgsql;

4. Create function for annotation statistics:
   CREATE OR REPLACE FUNCTION get_annotator_stats(
     annotator_id UUID,
     days_back INTEGER DEFAULT 30
   ) RETURNS TABLE (
     tasks_completed BIGINT,
     avg_accuracy NUMERIC,
     avg_time_spent INTEGER
   ) AS $$
   BEGIN
     RETURN QUERY
     SELECT
       COUNT(*)::BIGINT,
       AVG(a.confidence_score),
       AVG(a.time_spent)::INTEGER
     FROM annotations a
     WHERE a.user_id = annotator_id
     AND a.created_at >= NOW() - (days_back || ' days')::INTERVAL;
   END;
   $$ LANGUAGE plpgsql;

5. Add function comments explaining usage

```

---

## 📋 Migration Execution Sequence

**Prompt for Claude Code:**
```

Create a script to safely execute all migrations in sequence.

Task: Create scripts/run_migrations.py

Requirements:
1. Check database connection
2. Verify Neon PostgreSQL with asyncpg driver
3. Run alembic upgrade head
4. Verify all tables created
5. Run test queries to confirm RLS works
6. Generate migration report

Include error handling and rollback on failure.

Script should:
- Use DATABASE_URL from .env
- Print progress for each migration
- Verify table counts match expected
- Test tenant isolation with sample data
- Output success/failure summary

```
