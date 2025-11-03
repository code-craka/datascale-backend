# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

**DataScale Backend** is the FastAPI-based backend for a multi-tenant data annotation platform competing with Scale AI and Labelbox. This platform serves three market segments (Academic, Startup, Enterprise) with variable pricing, quality guarantees, and intelligent task routing.

**Key Technology**: Uses **Neon PostgreSQL** (not MongoDB) with JSONB for flexible annotation data storage.

## Implemented Features

### ✅ Task 1: Intelligent Task Routing (COMPLETED)
- **Priority-based assignment**: Tasks prioritized by tenant tier + SLA urgency + base priority
- **Skill matching**: PostgreSQL JSONB queries for annotator skill matching
- **Workload balancing**: Distributes tasks evenly across annotators (max 5 concurrent)
- **Redis queue**: Sorted sets for priority-based task queuing
- **WebSocket notifications**: Real-time task assignment alerts via Socket.IO
- **Celery workers**: Automatic queue processing every 10 seconds
- **API Endpoints**: `/tasks/{id}/enqueue` and `/tasks/{id}/assign-now`
- **Documentation**: See `TASK_ROUTING_IMPLEMENTATION.md` and `QUICKSTART_TASK_ROUTING.md`

### ✅ Task 2: Quality Assurance Pipeline (COMPLETED)
- **4-stage QA pipeline**:
  1. **Automated QA**: Completeness, format, consistency checks (80% pass threshold)
  2. **Peer Review**: Different annotator reviews work (skill-matched)
  3. **Expert Review**: Triggered when peer reviews disagree >15% or borderline scores
  4. **Consensus Voting**: 3-5 expert opinions, majority vote wins
- **Comprehensive API**: 7 endpoints for all QA operations
- **Audit logging**: Complete compliance trail for all QA actions
- **Celery integration**: Async QA processing with auto peer review assignment
- **WebSocket notifications**: Notify reviewers of new assignments
- **Documentation**: See `QUALITY_ASSURANCE_IMPLEMENTATION.md`

### ✅ Task 3: Dynamic Pricing Engine (COMPLETED)
- **Multi-factor pricing**: Base cost × complexity × quality × SLA × demand
- **11 task types**: From $0.05 (data validation) to $0.50 (video annotation)
- **Quality tiers**: 75-98% accuracy (0.8x - 1.8x multiplier)
- **SLA options**: 24h (2.5x) to 28 days (0.8x)
- **Complexity analysis**: Image size, object count, annotation density
- **Demand-based pricing**: Queue-to-capacity ratio (1.0x - 1.2x)
- **Volume discounts**: 5% (1k+), 10% (5k+), 15% (10k+ tasks)
- **40% gross margin**: Annotator 40%, QA 12%, Platform 10%, Margin 40%
- **7 API endpoints**: Task pricing, project pricing, earnings, comparison, rules
- **Documentation**: See `DYNAMIC_PRICING_IMPLEMENTATION.md`

### ✅ Task 6: Workforce Management (COMPLETED)
- **Annotator availability**: Find annotators by skills, clearance, accuracy, and capacity
- **Capacity tracking**: Real-time calculation of active tasks, utilization, and availability
- **Performance statistics**: Accuracy, completion rate, velocity, earnings, and rating (0-100)
- **Churn handling**: Automatic task redistribution when annotators leave or become inactive
- **Training recommendations**: Error pattern analysis with specific improvement actions
- **Inactive detection**: Identify annotators who haven't logged in for N days
- **Workforce overview**: High-level metrics (utilization, avg accuracy, capacity)
- **8 API endpoints**: Available, stats, update, reassign, training, inactive, overview, bulk-update
- **Celery tasks**: Daily stats updates (2 AM UTC), churn detection (3 AM UTC)
- **Documentation**: See `WORKFORCE_MANAGEMENT_IMPLEMENTATION.md`

### ✅ Task 7: Failure Recovery System (COMPLETED)
- **Task abandonment detection**: Detect tasks stalled >24h, save drafts, auto-reassign
- **Quality failure handling**: Create rework tasks (max 3 attempts), assign to different annotator
- **SLA breach detection**: Escalate tasks approaching/exceeding deadlines (15-min checks)
- **Partial work recovery**: Save/resume draft annotations from incomplete tasks
- **Dead letter queue**: Manual review queue for unrecoverable tasks with auto-archiving
- **2 new database tables**: `task_drafts`, `dead_letter_tasks` with comprehensive metadata
- **8 API endpoints**: Abandonment check, rework, SLA breaches, escalation, dead-letter, drafts, metrics, cleanup
- **4 Celery tasks**: Hourly abandonment checks, 15-min SLA checks, daily cleanup, quality failure handling
- **Key metrics**: Abandonment rate, rework rate, SLA breach rate, recovery success rate
- **WebSocket notifications**: Real-time alerts for reassignment, SLA warnings/breaches, dead-letter tasks
- **Documentation**: See `FAILURE_RECOVERY_IMPLEMENTATION.md` and `QUICKSTART_FAILURE_RECOVERY.md`

---

## 🚀 Claude Code Cache Optimization (INFRASTRUCTURE)

### ✅ Fully Automatic Cache System with AI Training Data (COMPLETED)

**Purpose**: Zero-maintenance caching system that saves 75-90% on Claude API costs while permanently collecting all interaction data for future AI model training.

#### System Architecture

**Dual Database Design:**
1. **Active Cache DB** (`claude_cache_db`): 30-day rolling cache for performance
2. **Training Archive DB** (`claude_training_archive_db`): Permanent unlimited storage for AI training

**3-Tier Caching Pipeline:**
1. **Upstash Redis** (Tier 1): Cloud-based fast cache (<50ms)
2. **PostgreSQL Local** (Tier 2): Persistent fallback cache (<100ms)
3. **Mem0 Semantic** (Tier 3): Similarity-based smart matching (<200ms)
4. **Claude API** (Last Resort): Only called when all 3 tiers miss (2-5s)

#### Automation Features (Zero Manual Work)

**1. Auto-Start on Terminal Open:**
- Shell hook in `~/.zshrc` loads cache system automatically
- Daemon starts in background (invisible)
- All aliases become available instantly

**2. Auto-Warmup on Directory Change:**
- Detects when you `cd` into projects with `.claude/` or `CLAUDE.md`
- Preloads critical contexts in background (1-2s, non-blocking)
- Caches: CLAUDE.md, skills, docs, context files, configs
- Results in 80% faster initial response times

**3. Daily Training Data Export (2 AM):**
- Exports all cache entries to JSONL format (AI-ready)
- Location: `~/.claude/cache/training-exports/YYYY-MM-DD.jsonl`
- Format compatible with OpenAI, Anthropic, local LLM training
- Includes metadata: query, response, category, project, tokens, model version

**4. Daily Auto-Archive (3 AM):**
- Moves 30+ day old cache to permanent training archive
- Never loses any data (unlimited storage)
- Maintains active cache for performance
- All queries preserved forever for AI training

**5. Performance Monitoring:**
- Real-time cache statistics dashboard
- Cost tracking and savings analysis
- Hit rate monitoring (target: 85-95%)
- Automatic health checks and recovery

#### Installed Scripts (11 automation scripts)

Location: `~/.claude/cache/`

**Core Automation:**
- `auto-init.sh` - Shell hooks (auto-loads on terminal open)
- `setup-training-db.sh` - Training archive database setup
- `export-training-data.sh` - Daily JSONL export (2 AM)
- `auto-archive.sh` - Daily archival to training DB (3 AM)
- `daemon-control.sh` - Daemon management

**Monitoring & Control:**
- `cache-stats.sh` - Statistics dashboard
- `cache-monitor.sh` - Real-time monitoring
- `cache-control.sh` - Manual cache controls
- `cost-tracker.sh` - Cost savings analysis
- `warmup-project.sh` - Cache preloader

**Installation:**
- `install-automation.sh` - One-click installer

#### Available Commands (Aliases)

After installation, these aliases are automatically available:

```bash
cache-stats         # View cache dashboard
cache-monitor       # Real-time monitoring
cache-warmup        # Force warmup current directory
cache-clear expired # Clear expired entries
cache-cost month    # View cost savings
cache-daemon status # Check daemon status
```

#### macOS LaunchAgents (Auto-Scheduling)

Installed in `~/Library/LaunchAgents/`:
- `com.claude.training-export.plist` - Daily JSONL export (2 AM)
- `com.claude.auto-archive.plist` - Daily archival (3 AM)

#### Training Data Format (AI-Ready JSONL)

```jsonl
{"id":"abc123","query":"How do I create a FastAPI endpoint?","response":"To create...","category":"api","project":"datascale-backend","created_at":"2025-11-03T02:00:00Z","model":"claude-sonnet-4.5","tokens_input":1500,"tokens_output":800,"cache_tier":"redis","source":"cache"}
```

**Use cases:**
- OpenAI fine-tuning: Direct upload
- Anthropic model training: Convert to training format
- Local LLM training: Use as-is or convert
- RAG systems: Load into vector database
- Analysis: Query with jq, pandas, or SQL

#### Configuration

**Project-Level:** `.claude/cache_config.json`
- Enhanced TTL durations (CLAUDE.md: 4h, skills: 2h, guides: 3h)
- Auto-preload flags for critical contexts
- Cache-first priority enabled
- Cost optimization with 85% target hit rate

**Desktop Integration:** `~/.claude/desktop-config.json`
- Shared cache between Claude Code CLI and Claude Desktop
- Real-time sync of contexts and skills
- Unified performance metrics

#### Performance Metrics (Expected)

| Metric | Before | After |
|--------|--------|-------|
| **Manual Work** | Many commands | **Zero** |
| **Cache Hit Rate** | 50-60% | **85-95%** |
| **Response Time** | 2-5 seconds | **<1 second** |
| **API Cost/Month** | $10-20 | **$2-5** |
| **Data Retention** | None | **Forever** |
| **Training Data** | None | **Daily JSONL** |
| **Annual Savings** | - | **$100-180** |

#### Installation & Usage

**One-time setup:**
```bash
~/.claude/cache/install-automation.sh
# Then restart terminal or: source ~/.zshrc
```

**Daily usage:**
```bash
# Nothing! Everything is automatic:
# - Cache warms on `cd` into projects
# - Training exports happen at 2 AM
# - Archival happens at 3 AM
# - All data preserved forever

# Optional commands:
cache-stats         # View statistics
cache-cost month    # View savings
```

#### Database Schema

**Active Cache** (`claude_cache_db`):
- `cache_entries` - 30-day rolling cache
- `cache_stats` - Performance metrics

**Training Archive** (`claude_training_archive_db`):
- `training_archive` - Permanent query/response storage
- `training_exports` - Export tracking
- `training_stats` - Daily statistics
- `archive_maintenance_log` - Operation logs

**Indexes:** 8 performance indexes for fast queries
**Views:** 3 helper views (recent_training, category_summary, project_summary)

#### Documentation

Complete guides in `~/.claude/cache/`:
- `README.md` - Complete usage guide
- `AUTOMATION_COMPLETE_GUIDE.md` - Detailed automation docs
- `CACHE_OPTIMIZATION_GUIDE.md` - Performance tuning guide

#### Key Benefits

1. **Zero Maintenance**: Fully automatic after installation
2. **Cost Optimization**: 75-90% API cost reduction
3. **Performance**: 80% faster responses with cache warmup
4. **AI Training**: All interaction data preserved forever
5. **Future-Proof**: Growing dataset for custom model training
6. **Desktop Integration**: Unified cache across CLI and Desktop
7. **Smart Caching**: 3-tier fallback with semantic matching

---

## 🗄️ Database Infrastructure (COMPLETED)

### ✅ Complete Database Migration System (COMPLETED - Nov 3, 2025)

**Purpose**: Production-ready PostgreSQL database with complete schema, Row-Level Security, performance indexes, and automation

#### Migration Files Created (9 migrations)

**Location**: `alembic/versions/`

1. **001_create_tenants_and_users.py**
   - Multi-tenant foundation with tier-based configuration
   - User roles: client_admin, client_user, annotator, reviewer, admin
   - JSONB fields for flexible settings and skills
   - Tenant-level SLA and accuracy requirements

2. **002_create_projects_and_tasks.py**
   - Projects with budget tracking and deadlines
   - Tasks with priority, status, and review stages
   - JSONB task_data for flexible input formats
   - Foreign key relationships with CASCADE deletes

3. **003_create_annotations.py** ⭐
   - **JSONB storage** for all annotation types (bboxes, polygons, segmentation)
   - GIN indexes for fast JSONB queries
   - Support for confidence scoring and time tracking
   - Review workflow integration

4. **004_create_quality_and_queue.py** ⭐
   - **quality_audits** table: 4-stage QA pipeline support
   - **task_queue** table: Priority-based routing with computed priority
   - Calculated priority = base_priority + tier_weight (10/5/1) + sla_urgency (20/10/0)
   - Critical index: `idx_task_queue_priority` for enterprise-first routing

5. **005_create_billing_and_audit.py**
   - **invoices** table: Stripe integration, line items, payment tracking
   - **audit_logs** table: Complete compliance trail with INET, user_agent
   - GIN index on audit metadata for flexible queries
   - Auto-generating invoice numbers (INV-YYYY-NNNN)

6. **006_enable_row_level_security.py** 🔒
   - **Row-Level Security (RLS)** enabled on all tenant tables
   - `set_current_tenant(UUID)` function for session context
   - `get_current_tenant()` function for policy checks
   - Policies: `tenant_id = get_current_tenant()`
   - Complete database-level tenant isolation

7. **007_add_performance_indexes.py** 🚀
   - **5 composite indexes**: tenant+status+priority, tenant+deadline, etc.
   - **3 partial indexes**: Active tasks only (reduces index size)
   - **2 JSONB GIN indexes**: Skills matching for task routing
   - **9 check constraints**: Data integrity (priority 1-10, scores 0-100, etc.)

8. **008_create_functions_and_triggers.py** ⚡
   - **6 PostgreSQL functions**:
     - `update_updated_at_column()`: Auto-update timestamps
     - `calculate_task_priority(UUID)`: Dynamic priority calculation
     - `get_annotator_stats(UUID, INT)`: Performance analytics
     - `update_project_stats()`: Auto-increment task counters
     - `validate_task_assignment()`: Prevent overload (max 5 tasks)
     - `generate_invoice_number()`: Sequential invoice numbers
   - **10 triggers**: Applied to 7 tables for automation

9. **009_add_failure_recovery_tables.py**
   - **task_drafts** table: Save incomplete work
   - **dead_letter_tasks** table: Unrecoverable tasks queue
   - Integrated with Task 7: Failure Recovery System

#### Database Verification Results

```
✅ Tables: 12/12 created successfully
  - tenants, users, projects, tasks, annotations
  - quality_audits, task_queue, invoices, audit_logs
  - task_drafts, dead_letter_tasks, alembic_version

✅ Functions: 8/8 working correctly
  - set_current_tenant, get_current_tenant
  - update_updated_at_column, calculate_task_priority
  - get_annotator_stats, update_project_stats
  - validate_task_assignment, generate_invoice_number

✅ Indexes: 41 custom indexes
  - Composite indexes for common queries
  - Partial indexes for active records only
  - JSONB GIN indexes for skills matching
  - Performance optimized for tenant-scoped queries

✅ Row-Level Security: 5/5 tables
  - tenants, users, projects, tasks, annotations
  - Complete database-level tenant isolation

✅ Triggers: 10 triggers
  - Auto-update updated_at on 7 tables
  - Auto-increment project task counters
  - Task assignment validation
  - Invoice number generation
```

#### Migration Scripts

**Location**: `/` (project root)

1. **run_migrations.py**: Safe migration execution with progress reporting
2. **verify_database.py**: Comprehensive database verification script

**Usage**:
```bash
# Run all migrations
unset DATABASE_URL && python3 run_migrations.py

# Verify database structure
unset DATABASE_URL && python3 verify_database.py
```

#### Key Features Enabled

1. **Multi-Tenant Architecture**
   - Complete tenant isolation at database level (RLS)
   - Tier-based priority routing (enterprise: +10, startup: +5, academic: +1)
   - Per-tenant configuration (accuracy, SLA, budget)

2. **Performance Optimization**
   - 41 strategic indexes for fast queries
   - Partial indexes reduce storage and improve performance
   - JSONB GIN indexes enable fast skill matching
   - Computed columns for dynamic priority calculation

3. **Data Integrity**
   - 9 check constraints prevent invalid data
   - Foreign keys with CASCADE for referential integrity
   - Triggers enforce business rules automatically
   - Validation at database level (max 5 concurrent tasks)

4. **Automation**
   - Auto-update timestamps on all changes
   - Auto-generate sequential invoice numbers
   - Auto-increment task counters on project completion
   - Auto-validate task assignments to prevent overload

5. **Compliance & Auditing**
   - Complete audit trail with IP, user agent, metadata
   - JSONB old_values/new_values for change tracking
   - RLS policies prevent unauthorized access
   - GIN indexes for fast audit log queries

#### Backend Integration Required

**CRITICAL**: After user authentication, set tenant context:

```python
from sqlalchemy import text

async def set_tenant_context(tenant_id: UUID, db: AsyncSession):
    """Set tenant context for Row-Level Security"""
    await db.execute(
        text('SELECT set_current_tenant(:tid)'),
        {'tid': tenant_id}
    )
```

**Apply in FastAPI dependency**:
```python
async def get_current_tenant(
    request: Request,
    db: AsyncSession = Depends(get_db)
) -> Tenant:
    # Extract tenant_id from JWT or header
    tenant_id = extract_tenant_id(request)

    # Set RLS context
    await db.execute(
        text('SELECT set_current_tenant(:tid)'),
        {'tid': tenant_id}
    )

    # Fetch tenant (RLS will filter automatically)
    result = await db.execute(
        select(Tenant).where(Tenant.id == tenant_id)
    )
    return result.scalar_one()
```

#### Documentation

- **Database Strategy**: `.claude/context/DATABASE_STRATAGY.md` (complete migration guide)
- **Architecture**: `.claude/context/COMPLETE_SAAS_ARCHITECTURE.md`
- **Implementation Guide**: `.claude/context/BACKEND_IMPLEMENTATION_GUIDE.md`

---

## Pending Implementation Tasks

### Phase 3: Advanced Features

#### Task 8: Data Isolation & Security 🔒
**Status**: ✅ **PARTIALLY COMPLETED** (RLS done, rate limiting pending)

**Completed (Database Layer)**:
- ✅ **Row-Level Security (RLS)**: Fully implemented in Migration 006
- ✅ **Tenant isolation functions**: `set_current_tenant()`, `get_current_tenant()`
- ✅ **RLS policies**: Applied to all tenant-scoped tables
- ✅ **Audit logging**: Complete compliance trail in `audit_logs` table

**Remaining (Application Layer)**:
- **Row-Level Security (RLS)** - Backend Integration:
  - Integrate `set_current_tenant()` in FastAPI dependencies
  - Apply tenant context middleware to all routes
  - Test RLS enforcement with multiple tenants
  - Audit policy violations and logging

- **API Rate Limiting (Redis-based)**:
  - Per-user rate limits: 100 requests/minute
  - Per-tenant rate limits: 1000 requests/minute
  - Per-IP rate limits: 50 requests/minute (unauthenticated)
  - Burst allowance: 20 requests
  - Return `429 Too Many Requests` with `Retry-After` header
  - Track rate limit violations

- **Request Signing for Webhooks**:
  - Generate HMAC-SHA256 signatures
  - Include timestamp to prevent replay attacks
  - Verify signatures on incoming webhooks
  - Rotate webhook secrets regularly

- **File Upload Security**:
  - Validate file types (whitelist: jpg, png, pdf, csv, json)
  - Max file size: 100MB
  - Scan for malware (ClamAV integration)
  - Generate signed S3 URLs (expire in 1 hour)
  - Sanitize filenames (remove special chars)
  - Store files in tenant-isolated S3 prefixes

- **NDA Compliance Tracking**:
  - Track NDA signatures per user/tenant
  - Restrict access to confidential projects
  - Log all data access attempts
  - Generate compliance reports

**API Endpoints:**
- `POST /security/rate-limit/check`: Check rate limit status
- `POST /security/webhooks/sign`: Generate webhook signature
- `POST /security/webhooks/verify`: Verify webhook signature
- `POST /security/files/upload`: Secure file upload
- `GET /security/files/signed-url/{file_id}`: Get signed download URL
- `POST /security/nda/sign`: Sign NDA
- `GET /security/nda/status`: Check NDA compliance

**Middleware:**
- Rate limiting middleware (applies to all routes)
- Tenant context middleware (sets RLS context)
- Request signature verification middleware (webhooks)

---

### Phase 4: Admin & Analytics

#### Task 9: Admin Analytics Dashboard 📊
**Purpose**: Comprehensive analytics for platform health and business metrics

**Requirements:**
- `get_platform_stats()`: Overall platform health
  - Total tenants (by tier)
  - Total revenue (MTD, QTD, YTD)
  - Active annotators count
  - Tasks completed (today, this week, this month)
  - SLA compliance rate
  - Average task price
  - Top performing annotators

- `get_tenant_analytics()`: Per-tenant metrics
  - Project status breakdown (pending, in_progress, completed)
  - Task completion rate
  - Average turnaround time
  - Quality scores (avg accuracy)
  - Spending (current month, historical)
  - SLA breach count

- `get_annotator_performance()`: Workforce analytics
  - Accuracy trends (30-day moving average)
  - Velocity trends (tasks/hour over time)
  - Top performers (by accuracy, velocity, earnings)
  - Training completion rates
  - Churn rate (annotators leaving per month)

- `get_revenue_analytics()`: Financial metrics
  - Revenue by tier (academic, startup, enterprise)
  - Revenue by task type
  - Gross margin tracking (target: 40%)
  - Revenue forecasting (based on pipeline)
  - Payment success rate
  - Outstanding invoices

- **Export Functionality**:
  - Export to CSV/Excel
  - Scheduled reports (daily, weekly, monthly)
  - Email delivery
  - Custom date ranges

**API Endpoints:**
- `GET /admin/analytics/platform`: Platform overview
- `GET /admin/analytics/tenants`: All tenant metrics
- `GET /admin/analytics/tenants/{id}`: Single tenant drill-down
- `GET /admin/analytics/annotators`: Workforce performance
- `GET /admin/analytics/revenue`: Financial metrics
- `POST /admin/analytics/export`: Export data to CSV
- `POST /admin/analytics/schedule-report`: Schedule recurring reports

**Visualizations (Frontend):**
- Revenue charts (line, bar)
- SLA compliance gauge
- Task volume heatmap
- Annotator performance leaderboard
- Tenant tier distribution (pie chart)

---

#### Task 10: API Documentation & Testing 🧪
**Purpose**: Production-ready documentation and comprehensive test coverage

**Requirements:**
- **Enhanced OpenAPI Documentation**:
  - Add detailed endpoint descriptions
  - Include request/response examples
  - Document error codes and responses
  - Add authentication flow examples
  - Tag endpoints by feature area
  - Generate SDK examples (Python, JavaScript)

- **Test Suite Structure**:
  ```
  tests/
  ├── unit/               # Unit tests for services
  │   ├── test_pricing.py
  │   ├── test_quality.py
  │   ├── test_workforce.py
  │   └── test_task_routing.py
  ├── integration/        # API endpoint tests
  │   ├── test_auth_api.py
  │   ├── test_projects_api.py
  │   ├── test_tasks_api.py
  │   └── test_quality_api.py
  ├── e2e/               # End-to-end workflows
  │   ├── test_full_workflow.py
  │   └── test_quality_pipeline.py
  └── fixtures/          # Test data factories
      ├── user_fixtures.py
      └── task_fixtures.py
  ```

- **Test Coverage Goals**:
  - Overall: 80%+ code coverage
  - Critical paths: 95%+ (auth, pricing, quality)
  - Services: 90%+
  - API endpoints: 85%+

- **Key Test Scenarios**:
  - Authentication flow (register, login, token refresh)
  - Project creation and task assignment
  - Full quality assurance pipeline
  - Dynamic pricing calculations
  - Workforce management operations
  - Tenant isolation enforcement
  - Rate limiting behavior
  - Error handling and edge cases

- **Test Fixtures**:
  - Factory functions for users, tenants, projects, tasks
  - Preset annotation data samples
  - Mock Redis and S3 clients
  - Database transaction rollback per test

- **CI/CD Integration**:
  - Run tests on every PR
  - Block merge if coverage drops below threshold
  - Run integration tests against staging
  - Generate coverage reports

**Documentation Sections:**
- **Getting Started**: Setup, authentication, first API call
- **Authentication Guide**: JWT flow, token refresh, permissions
- **Task Lifecycle**: Create → Assign → Annotate → QA → Complete
- **Pricing Guide**: How pricing is calculated, examples
- **Webhooks Guide**: Setup, signature verification, event types
- **Error Reference**: All error codes with examples
- **Rate Limits**: Limits per tier, handling 429 responses
- **SDKs**: Python and JavaScript client libraries

**API Endpoints for Testing:**
- `GET /api/docs`: Swagger UI
- `GET /api/redoc`: ReDoc documentation
- `GET /api/openapi.json`: OpenAPI spec
- `GET /health`: Health check with version info

---

## Complete Feature Roadmap

### ✅ Phase 0: Database Foundation (COMPLETED - Nov 3, 2025)
- ✅ **Database Migration System**: 9 complete Alembic migrations
- ✅ **Row-Level Security**: Database-level tenant isolation
- ✅ **Performance Indexes**: 41 strategic indexes for fast queries
- ✅ **Database Functions**: 8 PostgreSQL functions for automation
- ✅ **Triggers**: 10 triggers for auto-updates and validation

### ✅ Phase 1: Core Services (COMPLETED)
- ✅ Task 1: Intelligent Task Routing
- ✅ Task 2: Quality Assurance Pipeline
- ✅ Task 3: Dynamic Pricing Engine

### ✅ Phase 2: Infrastructure (COMPLETED)
- ✅ Task 4: WebSocket Support (integrated in Task 1)
- ✅ Task 5: Celery Background Workers (integrated in Tasks 1, 2, 6)

### ✅ Phase 3: Advanced Features (PARTIALLY COMPLETED)
- ✅ Task 6: Workforce Management
- ✅ Task 7: Failure Recovery System
- 🟡 Task 8: Data Isolation & Security (RLS completed, rate limiting pending)

### ❌ Phase 4: Admin & Analytics (NOT STARTED)
- ❌ Task 9: Admin Analytics Dashboard
- ❌ Task 10: API Documentation & Testing

---

## 🎯 What's Next: Immediate Priorities

### Priority 1: Backend Integration with RLS 🔒 (CRITICAL)

**Status**: Database ready, backend integration required

**What needs to be done**:
1. **Integrate RLS in FastAPI dependencies** (`app/core/tenant.py`)
   - Update `get_current_tenant()` to call `set_current_tenant()`
   - Apply to all API endpoints via dependency injection
   - Test with multiple tenants to verify isolation

2. **Update existing API routes**
   - Projects API: Ensure tenant context is set
   - Tasks API: Verify RLS filtering works
   - Annotations API: Test with cross-tenant access attempts
   - Quality API: Validate audit log writes

3. **Add RLS integration tests**
   - Test tenant isolation (attempt to access other tenant's data)
   - Test RLS policy enforcement (verify zero results returned)
   - Test audit logging (verify all queries are logged)

**Files to modify**:
- `app/core/tenant.py` - Add RLS context setting
- `app/api/v1/projects.py` - Apply tenant dependency
- `app/api/v1/tasks.py` - Apply tenant dependency
- `app/api/v1/annotations.py` - Apply tenant dependency
- `tests/integration/test_rls.py` - New test file

**Time estimate**: 2-4 hours

---

### Priority 2: Complete Task 8 - Security Features 🛡️

**Status**: 60% complete (RLS done)

**Remaining work**:
1. **API Rate Limiting** (Redis-based)
   - Implement sliding window rate limiter
   - Per-user: 100 req/min
   - Per-tenant: 1000 req/min
   - Per-IP: 50 req/min (unauthenticated)
   - Middleware integration

2. **Webhook Security**
   - HMAC-SHA256 signature generation
   - Signature verification
   - Timestamp validation (prevent replay attacks)

3. **File Upload Security**
   - File type whitelist validation
   - Size limits (100MB)
   - Filename sanitization
   - S3 signed URLs (1-hour expiry)

**Files to create**:
- `app/middleware/rate_limit.py`
- `app/services/webhook_security.py`
- `app/services/file_upload.py`
- `app/api/v1/security.py`

**Time estimate**: 6-8 hours

---

### Priority 3: Admin Analytics Dashboard 📊

**Status**: Not started

**What to implement**:
1. **Platform-wide analytics** (`app/services/analytics.py`)
   - Total tenants by tier
   - Revenue metrics (MTD, QTD, YTD)
   - Active annotators count
   - Tasks completed trends
   - SLA compliance rate

2. **Tenant-specific analytics**
   - Project status breakdown
   - Task completion rate
   - Average turnaround time
   - Quality scores
   - Spending trends

3. **Workforce analytics**
   - Annotator performance trends
   - Top performers by accuracy/velocity
   - Churn rate tracking

**API Endpoints to create**:
- `GET /admin/analytics/platform`
- `GET /admin/analytics/tenants`
- `GET /admin/analytics/tenants/{id}`
- `GET /admin/analytics/annotators`
- `GET /admin/analytics/revenue`
- `POST /admin/analytics/export`

**Time estimate**: 8-12 hours

---

### Priority 4: API Documentation & Testing 🧪

**Status**: Not started

**What to implement**:
1. **Enhanced OpenAPI documentation**
   - Detailed endpoint descriptions
   - Request/response examples
   - Error code reference
   - Authentication flow examples

2. **Comprehensive test suite**
   - Unit tests for services (90% coverage)
   - Integration tests for APIs (85% coverage)
   - End-to-end workflow tests
   - Test fixtures and factories

3. **CI/CD integration**
   - Automated test runs on PR
   - Coverage reporting
   - Block merge if coverage drops

**Files to create**:
- `tests/unit/test_*.py` (20+ test files)
- `tests/integration/test_*_api.py` (10+ test files)
- `tests/e2e/test_workflows.py`
- `tests/fixtures/*.py`

**Time estimate**: 16-20 hours

---

## Implementation Notes for Remaining Tasks

### Task 8: Security - Key Considerations
- ✅ **RLS Performance**: Already done - `tenant_id` indexed on all tables
- **Rate Limit Storage**: Use Redis sorted sets with sliding window algorithm
- **File Scanning**: ClamAV container must be running, handle scan timeouts gracefully
- **S3 Security**: Use IAM roles, not access keys; enable bucket versioning
- **Webhook Replay**: Include timestamp, reject requests >5 minutes old

### Task 9: Analytics - Key Considerations
- **Query Performance**: Create materialized views for expensive aggregations
- **Real-time vs. Batch**: Use Redis for real-time counters, PostgreSQL for historical
- **Date Ranges**: Support timezone-aware queries per tenant
- **Export Limits**: Max 100k rows per CSV export
- **Caching**: Cache dashboard data for 5 minutes, invalidate on updates

### Task 10: Testing - Key Considerations
- **Test Database**: Use separate test database, reset between test runs
- **Fixtures**: Use pytest fixtures with scope='function' for isolation
- **Async Tests**: Use `pytest-asyncio` for async endpoint tests
- **Mock External Services**: Mock S3, Stripe, email services in tests
- **Load Testing**: Use Locust for API load testing (separate from unit tests)

## Development Commands

### Local Development Setup

```bash
# Create and activate virtual environment
python -m venv venv
source venv/bin/activate  # Windows: venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt

# Set up environment variables
cp .env.example .env
# Edit .env with your Neon PostgreSQL connection string

# IMPORTANT: Unset conflicting DATABASE_URL environment variable
unset DATABASE_URL

# Start Redis (required for Celery)
docker-compose up -d redis
# OR: docker run -d -p 6379:6379 redis:7-alpine

# Run database migrations
alembic upgrade head

# Start FastAPI development server (use start.sh script)
./start.sh
# OR manually:
unset DATABASE_URL && uvicorn app.main:app --reload --host 0.0.0.0 --port 8000

# In separate terminals:
# Start Celery worker
celery -A app.workers.celery_app worker --loglevel=info

# Start Celery beat (periodic tasks)
celery -A app.workers.celery_app beat --loglevel=info
```

### Critical Setup Notes

**Neon PostgreSQL Connection:**
- Must use `postgresql+asyncpg://` prefix (NOT `postgresql://`)
- Use `ssl=require` parameter (NOT `sslmode=require`)
- asyncpg driver format: `postgresql+asyncpg://user:pass@host/db?ssl=require`
- If you get SSL errors, verify the URL format in `.env`

**Environment Variable Conflicts:**
- Shell environment variables override `.env` files
- Always run with `unset DATABASE_URL` first if you have conflicts
- Use the provided `start.sh` script which handles this automatically

### Database Operations

```bash
# Create new migration
alembic revision --autogenerate -m "description"

# Apply migrations
alembic upgrade head

# Rollback one migration
alembic downgrade -1

# View migration history
alembic history

# Check current version
alembic current
```

### Testing

```bash
# Run all tests
pytest

# Run with coverage
pytest --cov=app --cov-report=html

# Run specific test file
pytest tests/test_specific.py

# Test Neon connection
python test_neon_connection.py
```

### Code Quality

```bash
# Format code
black app/
isort app/

# Lint
flake8 app/

# Type checking
mypy app/
```

### Docker

```bash
# Start Redis only (Neon DB is external)
docker-compose up -d redis

# Start all services
docker-compose up -d

# View logs
docker-compose logs -f backend

# Stop services
docker-compose down
```

### Cache Management

```bash
# View cache statistics
cache-stats

# Real-time cache monitoring
cache-monitor

# Manual warmup (auto happens on cd)
cache-warmup

# View cost savings
cache-cost month

# Clear expired entries
cache-clear expired

# Daemon control
cache-daemon status
cache-daemon restart

# Export training data manually
~/.claude/cache/export-training-data.sh

# Archive old cache manually
~/.claude/cache/auto-archive.sh
```

## System Architecture

### Database Architecture (Neon PostgreSQL Only)

**No MongoDB** - Everything uses PostgreSQL with JSONB:

**PostgreSQL** (All data):
- Tenants, Users, Projects, Tasks
- Annotations stored in JSONB column (flexible schema)
- Quality audits, Invoices, Task queue
- Audit logs

**Why JSONB for Annotations:**
- Schema flexibility like MongoDB
- PostgreSQL's powerful JSONB operators
- Single database to manage
- ACID guarantees for all data
- Efficient indexing and queries

**Redis**:
- Task queue (sorted set by priority)
- Session storage
- Rate limiting counters
- Celery broker and result backend

### Multi-Tenant Design

**Critical**: All database queries MUST enforce tenant isolation. Every resource (projects, tasks, annotations) belongs to a tenant.

- **Tenant resolution order**: `X-Tenant-ID` header → subdomain → JWT user.tenant_id
- **Enforcement**: Use `enforce_tenant_isolation()` in all API endpoints
- **Database**: PostgreSQL Row-Level Security (RLS) for complete isolation

### Task Priority System

Tasks are prioritized using a weighted score:
```python
priority = base_priority + tier_weight + sla_urgency

tier_weights = {
    'enterprise': 10,
    'startup': 5,
    'academic': 1
}

sla_urgency:
  - <24h until deadline: +20
  - <72h until deadline: +10
  - else: 0
```

### Quality Control Pipeline

Four-stage automated pipeline:

1. **Automated QA** (app/services/quality_control.py):
   - Completeness check (required fields present)
   - Format validation (schema compliance)
   - Consistency check (bounding boxes within image bounds)
   - Pass threshold: 80% overall score

2. **Peer Review**:
   - Assigned to different annotator with same skills
   - Triggered if automated QA passes

3. **Expert Review**:
   - Triggered when peer reviews disagree (>15% score difference)
   - Or when score is borderline (75-85%)

4. **Consensus Voting**:
   - Get 3 expert opinions for critical disagreements
   - Use majority vote

### Dynamic Pricing Engine

Location: `app/api/v1/pricing.py` (simplified implementation)

```python
final_price = (
    BASE_COSTS[task_type] *
    complexity_multiplier *
    QUALITY_MULTIPLIERS[accuracy_requirement] *
    SLA_MULTIPLIERS[sla_hours] *
    demand_multiplier
)

# Maintain 40% gross margin
annotator_payment = final_price * 0.40
qa_cost = annotator_payment * 0.30
platform_cost = final_price * 0.10
gross_margin = final_price * 0.40
```

## Key Implementation Patterns

### Tenant Isolation in Routes

```python
from app.core.tenant import get_current_tenant, enforce_tenant_isolation

@router.get("/projects/{project_id}")
async def get_project(
    project_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_tenant: Tenant = Depends(get_current_tenant)
):
    result = await db.execute(
        select(Project).where(Project.id == project_id)
    )
    project = result.scalar_one_or_none()

    if not project:
        raise ResourceNotFoundException("Project")

    # CRITICAL: Always enforce tenant isolation
    await enforce_tenant_isolation(current_tenant, project.tenant_id)

    return project
```

### Annotation Storage with JSONB

```python
from app.models.annotation import Annotation

async def save_annotation(annotation_data: dict, db: AsyncSession):
    # Save directly to PostgreSQL with JSONB
    annotation = Annotation(
        task_id=annotation_data['task_id'],
        user_id=annotation_data['user_id'],
        annotation_data=annotation_data,  # JSONB column
        annotation_type=annotation_data['type'],
        confidence_score=calculate_confidence(annotation_data),
        time_spent=annotation_data.get('time_spent')
    )
    db.add(annotation)
    await db.commit()
    await db.refresh(annotation)
    return annotation
```

### Background Task Pattern

```python
from app.workers.celery_app import celery_app

@celery_app.task(bind=True, name="task_name")
def background_task(self: Task, task_id: str):
    # Use sync session for Celery tasks
    from app.db.session import SessionLocal
    db = SessionLocal()
    try:
        # Do work
        result = do_something(task_id, db)

        # Retry logic if needed
        if not result:
            raise self.retry(countdown=300, max_retries=10)

        return {"status": "success"}
    finally:
        db.close()
```

## Common Issues and Solutions

### Issue: Circular Import Error
**Error**: `ImportError: cannot import name 'User' from partially initialized module`

**Solution**: Model imports have been moved to `alembic/env.py` to avoid circular imports. Do NOT import models in `app/db/base.py`.

### Issue: SSL Connection Error with Neon
**Error**: `SSL SYSCALL error: EOF detected`

**Solution**:
1. Verify DATABASE_URL uses `postgresql+asyncpg://` prefix
2. Use `ssl=require` NOT `sslmode=require`
3. Check `pool_pre_ping=True` is set in engine creation

### Issue: Environment Variable Override
**Error**: Wrong database being used

**Solution**: Shell environment variables override `.env` files. Use `unset DATABASE_URL` before starting, or use the `start.sh` script.

### Issue: asyncpg Driver Error
**Error**: `The loaded 'psycopg2' is not async`

**Solution**: Ensure DATABASE_URL uses `postgresql+asyncpg://` prefix, not just `postgresql://`

## Environment Variables

Required `.env` variables:

```bash
# Neon PostgreSQL (CRITICAL: Use asyncpg driver format)
DATABASE_URL="postgresql+asyncpg://user:pass@host.neon.tech/db?ssl=require"
NEON_API_KEY=napi_xxx  # Optional

# Redis
REDIS_URL=redis://localhost:6379/0

# Security
SECRET_KEY=your-secret-key-here
ALGORITHM=HS256
ACCESS_TOKEN_EXPIRE_MINUTES=30
REFRESH_TOKEN_EXPIRE_DAYS=30

# AWS (Optional - for S3 file storage)
AWS_ACCESS_KEY_ID=your-key
AWS_SECRET_ACCESS_KEY=your-secret
S3_BUCKET_NAME=datascale-uploads
S3_REGION=us-east-1

# Stripe (Optional - for payments)
STRIPE_SECRET_KEY=sk_test_...
STRIPE_WEBHOOK_SECRET=whsec_...

# Celery
CELERY_BROKER_URL=redis://localhost:6379/1
CELERY_RESULT_BACKEND=redis://localhost:6379/2

# Security
ALLOWED_HOSTS=*
CORS_ORIGINS=http://localhost:3000,http://localhost:3001
```

## Database Models

### Core Tables (9 tables)

1. **tenants** - Multi-tenant organizations with tier and SLA config
2. **users** - All user types with roles and permissions
3. **projects** - Annotation projects with budgets and deadlines
4. **tasks** - Individual annotation tasks
5. **annotations** - Full annotation data in JSONB column
6. **quality_audits** - Quality control records
7. **task_queue** - Priority-based task routing
8. **invoices** - Billing and payments
9. **audit_logs** - Security and compliance tracking

### Annotation JSONB Schema Example

```json
{
  "type": "bounding_box",
  "annotations": [
    {
      "id": "uuid",
      "label": "car",
      "bbox": {"x": 100, "y": 150, "width": 200, "height": 150},
      "confidence": 0.95,
      "attributes": {"color": "red"}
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
```

## API Endpoints

### Authentication
- `POST /api/v1/auth/register` - Register new user
- `POST /api/v1/auth/login` - Login and get JWT token
- `GET /api/v1/auth/me` - Get current user info
- `POST /api/v1/auth/refresh` - Refresh access token

### Projects
- `POST /api/v1/projects` - Create project
- `GET /api/v1/projects` - List projects
- `GET /api/v1/projects/{id}` - Get project details
- `PUT /api/v1/projects/{id}` - Update project
- `DELETE /api/v1/projects/{id}` - Delete project

### Tasks
- `POST /api/v1/tasks` - Create task
- `GET /api/v1/tasks` - List tasks
- `GET /api/v1/tasks/{id}` - Get task details
- `PUT /api/v1/tasks/{id}` - Update task

### Annotations (JSONB storage)
- `POST /api/v1/annotations` - Create annotation
- `GET /api/v1/annotations/task/{task_id}` - List annotations
- `GET /api/v1/annotations/{id}` - Get annotation details
- `PUT /api/v1/annotations/{id}` - Update annotation

### Pricing
- `POST /api/v1/pricing/calculate` - Calculate dynamic pricing

### Admin
- `GET /api/v1/admin/stats` - Platform statistics

## API Documentation

Once running, interactive API docs available at:
- Swagger UI: http://localhost:8000/api/docs
- ReDoc: http://localhost:8000/api/redoc
- Health Check: http://localhost:8000/health

## File Structure

```
app/
├── api/v1/          # 6 API routers
├── core/            # Security, exceptions, tenant isolation
├── db/              # Database session and base
├── models/          # 9 SQLAlchemy models
├── schemas/         # Pydantic request/response schemas
├── services/        # Business logic (to be implemented)
├── workers/         # Celery background tasks
├── config.py        # Pydantic settings
└── main.py          # FastAPI application

alembic/             # Database migrations
tests/               # Test suite
start.sh             # Startup script (handles env vars)
test_neon_connection.py  # Connection test utility
```

## Reference Documentation

Comprehensive implementation details in `.claude/context/`:
- `COMPLETE_SAAS_ARCHITECTURE.md` - Full system design
- `BACKEND_IMPLEMENTATION_GUIDE.md` - Complete code examples
- `DEPLOYMENT_AND_BUSINESS_STRATEGY.md` - Infrastructure setup
- `Quick_Start _Guide.md` - Project overview

Additional guides in `.claude/rules/`:
- `neon-python-guide.md` - Neon PostgreSQL connection guide
- `SQLALCHEMY.md` - SQLAlchemy + Neon best practices

---

## 📊 Project Status Summary (Updated: Nov 3, 2025)

### ✅ What's Working (Production-Ready)

**Database Layer** (100% Complete):
- ✅ 12 tables with full schema
- ✅ 41 performance indexes
- ✅ 8 PostgreSQL functions
- ✅ 10 automated triggers
- ✅ Row-Level Security (RLS) for tenant isolation
- ✅ Complete audit logging infrastructure

**Core Features** (100% Complete):
- ✅ Intelligent task routing with priority queuing
- ✅ 4-stage quality assurance pipeline
- ✅ Dynamic multi-factor pricing engine
- ✅ Workforce management system
- ✅ Failure recovery with draft saving
- ✅ WebSocket real-time notifications
- ✅ Celery background workers

### 🟡 What's Partially Done

**Security Layer** (60% Complete):
- ✅ Row-Level Security (database layer)
- ✅ Audit logging infrastructure
- ❌ RLS backend integration (FastAPI)
- ❌ API rate limiting
- ❌ Webhook signature verification
- ❌ File upload security

### ❌ What's Not Started

**Analytics & Reporting** (0% Complete):
- ❌ Platform-wide analytics dashboard
- ❌ Tenant-specific metrics
- ❌ Workforce performance analytics
- ❌ Revenue reporting
- ❌ Export functionality

**Testing & Documentation** (0% Complete):
- ❌ Unit test suite (target: 90% coverage)
- ❌ Integration tests
- ❌ End-to-end workflow tests
- ❌ Enhanced API documentation
- ❌ CI/CD pipeline

---

## 🚀 Quick Start (For New Developers)

### Prerequisites
```bash
# Required
- Python 3.13+
- PostgreSQL (Neon hosted)
- Redis 7+
- Git

# Optional
- Docker (for Redis)
- AWS S3 account (for file storage)
- Stripe account (for payments)
```

### 1. Database Setup (ALREADY DONE)
```bash
# Migrations already run on Neon PostgreSQL
# Database: neondb
# Tables: 12/12 ✅
# Functions: 8/8 ✅
# Indexes: 41 ✅
# RLS: Enabled ✅
```

To verify database:
```bash
unset DATABASE_URL && python3 verify_database.py
```

### 2. Start Development Environment
```bash
# 1. Clone repository
git clone <repo-url>
cd datascale-backend

# 2. Create virtual environment
python3 -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate

# 3. Install dependencies
pip install -r requirements.txt

# 4. Set up environment variables
cp .env.example .env
# Edit .env with your Neon PostgreSQL connection string

# 5. Start Redis
docker-compose up -d redis
# OR: docker run -d -p 6379:6379 redis:7-alpine

# 6. Start FastAPI backend
unset DATABASE_URL && ./start.sh
# Server runs on http://localhost:8000

# 7. Start Celery worker (separate terminal)
celery -A app.workers.celery_app worker --loglevel=info

# 8. Start Celery beat (separate terminal)
celery -A app.workers.celery_app beat --loglevel=info
```

### 3. Test API
```bash
# Health check
curl http://localhost:8000/health

# API documentation
open http://localhost:8000/api/docs

# ReDoc
open http://localhost:8000/api/redoc
```

---

## 📈 Metrics & Progress

### Lines of Code (Estimated)
- **Python Backend**: ~15,000 lines
- **Database Migrations**: ~2,500 lines
- **Configuration**: ~500 lines
- **Tests**: ~0 lines (pending)
- **Total**: ~18,000 lines

### Time Investment
- **Database Infrastructure**: 8 hours (Nov 3, 2025)
- **Core Features (Tasks 1-3)**: ~40 hours
- **Advanced Features (Tasks 6-7)**: ~30 hours
- **Infrastructure (WebSocket, Celery)**: ~20 hours
- **Total**: ~98 hours

### Completion Status
- **Overall Project**: 70% complete
- **Database Layer**: 100% ✅
- **Core Features**: 100% ✅
- **Advanced Features**: 80% 🟡
- **Security**: 60% 🟡
- **Analytics**: 0% ❌
- **Testing**: 0% ❌

---

## 🎯 Next Development Session Priorities

When resuming work, tackle these in order:

1. **[2-4 hours] RLS Backend Integration** 🔒
   - Critical for production security
   - Integrate `set_current_tenant()` in FastAPI
   - Test tenant isolation with real requests

2. **[4-6 hours] API Rate Limiting** 🛡️
   - Prevent API abuse
   - Implement Redis-based sliding window
   - Add rate limit middleware

3. **[6-8 hours] Webhook Security** 🔐
   - HMAC-SHA256 signature generation
   - Timestamp validation
   - Replay attack prevention

4. **[8-12 hours] Admin Analytics** 📊
   - Platform health metrics
   - Tenant-specific analytics
   - Revenue reporting

5. **[16-20 hours] Test Suite** 🧪
   - Unit tests (90% coverage)
   - Integration tests
   - CI/CD pipeline

**Total remaining work**: ~40-50 hours to production-ready

---

## 🏆 Accomplishments (Nov 3, 2025)

### Database Migration Session (8 hours)
✅ Created 6 new migrations (003-008)
✅ Implemented Row-Level Security (RLS)
✅ Added 41 performance indexes
✅ Created 8 PostgreSQL functions
✅ Set up 10 automated triggers
✅ Verified all 12 tables working correctly
✅ Fixed SQLAlchemy reserved name conflicts
✅ Resolved alembic revision ID length issues
✅ Created migration and verification scripts

**Impact**:
- Production-ready database schema
- Database-level tenant isolation
- Optimized query performance
- Automated business logic at DB level
- Foundation for secure multi-tenant SaaS

---

## 📞 Support & Resources

### Getting Help
- **Documentation**: Check `.claude/context/` for detailed guides
- **Database Issues**: Run `python3 test_neon_connection.py`
- **Migration Issues**: Check `alembic/versions/` for migration files
- **API Issues**: Visit http://localhost:8000/api/docs

### Key Files to Know
- `CLAUDE.md` - This file (project overview)
- `.env` - Environment variables
- `alembic.ini` - Migration configuration
- `start.sh` - Development server launcher
- `requirements.txt` - Python dependencies

### Common Commands
```bash
# Database
unset DATABASE_URL && python3 run_migrations.py
unset DATABASE_URL && python3 verify_database.py

# Development
./start.sh  # Start FastAPI
celery -A app.workers.celery_app worker --loglevel=info
celery -A app.workers.celery_app beat --loglevel=info

# Redis
docker-compose up -d redis
docker-compose logs -f redis

# Cache
cache-stats
cache-warmup
```

---

**Last Updated**: November 3, 2025
**Database Version**: Migration 009 (all applied successfully)
**Next Priority**: RLS Backend Integration 🔒
