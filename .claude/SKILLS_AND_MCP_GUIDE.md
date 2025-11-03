# DataScale Backend - Skills & MCP Resources Guide

## Overview

This guide documents the custom skills, MCP (Model Context Protocol) resources, and caching strategies configured for the DataScale backend project to optimize Claude Code's understanding and responses.

**Version:** 1.0.0
**Last Updated:** 2024

---

## Table of Contents

1. [MCP Resources](#mcp-resources)
2. [Custom Skills](#custom-skills)
3. [Caching Strategy](#caching-strategy)
4. [Slash Commands](#slash-commands)
5. [Usage Guidelines](#usage-guidelines)
6. [Performance Optimization](#performance-optimization)

---

## MCP Resources

MCP resources provide structured access to project documentation and context. Configuration: `.claude/mcp_resources.json`

### Primary Resources

| Name | Path | Priority | Description |
|------|------|----------|-------------|
| **project_overview** | `CLAUDE.md` | Critical | Main project overview, implemented features, pending tasks |
| **backend_implementation** | `.claude/context/BACKEND_IMPLEMENTATION_GUIDE.md` | High | FastAPI, SQLAlchemy patterns, service layer |
| **sqlalchemy_patterns** | `.claude/rules/SQLALCHEMY.md` | High | Database patterns for Neon PostgreSQL |

### Feature-Specific Resources

| Name | Path | Triggers | Description |
|------|------|----------|-------------|
| **project_architecture** | `.claude/context/COMPLETE_SAAS_ARCHITECTURE.md` | architecture, design, schema | Complete SaaS architecture and database design |
| **deployment_strategy** | `.claude/context/DEPLOYMENT_AND_BUSINESS_STRATEGY.md` | deploy, infrastructure, devops | Deployment and infrastructure guide |
| **neon_postgresql_guide** | `.claude/rules/neon-python-guide.md` | neon, postgresql, asyncpg | Neon PostgreSQL connection and usage |

### Resource Loading Strategy

```json
{
  "preload_on_session_start": true,
  "cache_ttl_minutes": 60-120,
  "smart_loading": {
    "enabled": true,
    "analyze_recent_queries": true
  }
}
```

---

## Custom Skills

Custom skills provide implementation patterns and templates for common development tasks. All skills are in `.claude/skills/`

### 1. FastAPI Endpoint Creation

**File:** `.claude/skills/fastapi-endpoint.md`
**Purpose:** Create REST API endpoints with tenant isolation
**When to Use:** Creating new API routes, CRUD operations

**Features:**
- Complete CRUD template (Create, List, Get, Update, Delete)
- Tenant isolation enforcement
- Async SQLAlchemy patterns
- Error handling
- Pydantic schemas

**Example Usage:**
```bash
# When creating a new endpoint, reference this skill
"Create a new endpoint for managing {resource}"
```

**Key Patterns:**
- Tenant isolation: `enforce_tenant_isolation(current_tenant, resource.tenant_id)`
- Async queries: `await db.execute(select(Model).where(...))`
- Response models: Always specify Pydantic response schemas

---

### 2. Neon PostgreSQL Operations

**File:** `.claude/skills/neon-database-operations.md`
**Purpose:** Database operations with Neon PostgreSQL and asyncpg
**When to Use:** Database models, migrations, JSONB queries

**Features:**
- Database connection patterns
- Model creation templates
- JSONB query patterns
- Alembic migrations
- Performance optimization

**Critical Connection Pattern:**
```python
# CORRECT
DATABASE_URL = "postgresql+asyncpg://user:pass@host/db?ssl=require"

# WRONG
DATABASE_URL = "postgresql://..."  # Missing asyncpg driver
DATABASE_URL = "...?sslmode=require"  # Wrong SSL parameter
```

**JSONB Query Examples:**
```python
# Query JSONB field
.where(Model.data['key'].astext == 'value')

# JSONB array contains
.where(Model.skills.contains(['skill1', 'skill2']))

# Key exists
.where(Model.data.has_key('field'))
```

---

### 3. Quality Assurance Pipeline

**File:** `.claude/skills/quality-assurance-pipeline.md`
**Purpose:** Implement and extend the 4-stage QA pipeline
**When to Use:** Adding QA checks, implementing reviews, audit trails

**QA Stages:**
1. **Automated QA** (80% threshold)
   - Completeness, format, consistency checks
2. **Peer Review**
   - Skill-matched annotator reviews
3. **Expert Review**
   - Triggered on disagreement (>15%) or borderline scores
4. **Consensus Voting**
   - 3-5 expert opinions, majority vote

**Service Pattern:**
```python
class QualityControlService:
    async def run_automated_qa(self, annotation) -> Dict
    async def assign_peer_review(self, annotation, exclude_user) -> QualityAudit
    async def submit_peer_review(self, audit_id, score, feedback) -> QualityAudit
    async def get_qa_history(self, annotation_id) -> List[QualityAudit]
```

---

### 4. Task Routing & Celery

**File:** `.claude/skills/task-routing-celery.md`
**Purpose:** Intelligent task routing and background processing
**When to Use:** Task queues, background tasks, periodic jobs

**Priority Calculation:**
```python
priority = base_priority + tier_weight + sla_urgency

tier_weights = {
    'enterprise': 10,
    'startup': 5,
    'academic': 1
}
```

**Redis Queue Management:**
- Sorted sets for priority-based queuing
- Task metadata storage
- Queue size tracking

**Celery Patterns:**
```python
@celery_app.task(bind=True, name="task_name", max_retries=3)
def my_task(self, arg):
    db = SessionLocal()
    try:
        # Work with sync session
        result = do_work(arg, db)
        if not result:
            raise self.retry(countdown=300)
        return {"status": "success"}
    finally:
        db.close()
```

**Periodic Tasks:**
```python
celery_app.conf.beat_schedule = {
    'task-name': {
        'task': 'app.workers.tasks.my_task',
        'schedule': crontab(hour=2, minute=0)
    }
}
```

---

### 5. Dynamic Pricing

**File:** `.claude/skills/dynamic-pricing.md`
**Purpose:** Calculate multi-factor pricing for annotation tasks
**When to Use:** Pricing calculations, cost estimates, payments

**Pricing Formula:**
```python
final_price = (
    BASE_COSTS[task_type] *
    complexity_multiplier *
    quality_multiplier *
    sla_multiplier *
    demand_multiplier *
    (1 - volume_discount)
)
```

**Cost Breakdown (40% Gross Margin):**
- Annotator Payment: 40%
- QA Cost: 12% (30% of annotator cost)
- Platform Cost: 10%
- Gross Margin: 40%

**Multipliers:**
- Quality: 0.8x (75%) to 1.8x (98% accuracy)
- SLA: 0.8x (4 weeks) to 2.5x (24 hours)
- Volume: 5% (1k+), 10% (5k+), 15% (10k+ tasks)

---

## Caching Strategy

Configuration: `.claude/cache_config.json`

### Cache Tiers

**Tier 1 - Critical (120 min cache):**
- CLAUDE.md (project overview)
- Backend implementation guide
- SQLAlchemy patterns

**Tier 2 - High (90 min cache):**
- Complete architecture
- Feature-specific skills

**Tier 3 - Medium (60 min cache):**
- Deployment guides
- Testing documentation

**Tier 4 - Low (45 min cache):**
- Quick start guides
- Reference documentation

### Smart Loading

**Context Hints** - Auto-load relevant skills based on query patterns:

| Query Pattern | Auto-Load Skills |
|---------------|------------------|
| `create.*endpoint\|api.*route` | fastapi-endpoint.md, backend guide |
| `database\|query\|migration` | neon-database-operations.md, sqlalchemy |
| `quality\|qa\|review` | quality-assurance-pipeline.md |
| `celery\|background\|task.*queue` | task-routing-celery.md |
| `pricing\|cost\|payment` | dynamic-pricing.md |
| `tenant\|isolation\|multi-tenant` | architecture, backend guide |

### Cache Invalidation

```json
{
  "on_file_change": ["CLAUDE.md", "app/models/*.py"],
  "on_git_commit": true,
  "on_manual_request": true
}
```

### Performance Settings

```json
{
  "max_cache_size_mb": 50,
  "compression_enabled": true,
  "smart_preloading": {
    "enabled": true,
    "session_learning": true
  }
}
```

---

## Slash Commands

Custom slash commands in `.claude/commands/` for common tasks:

### /create-endpoint

**Description:** Create new FastAPI endpoint
**Usage:** `/create-endpoint {resource_name}`
**Actions:**
1. Creates router in `app/api/v1/{resource}.py`
2. Creates schemas in `app/schemas/{resource}.py`
3. Includes tenant isolation
4. Full CRUD operations

### /create-migration

**Description:** Create database migration
**Usage:** `/create-migration {description}`
**Actions:**
1. Generates Alembic migration
2. Reviews migration SQL
3. Applies to Neon database
4. Includes index creation for JSONB

### /create-celery-task

**Description:** Create background task
**Usage:** `/create-celery-task {task_name}`
**Actions:**
1. Creates task in `app/workers/tasks.py`
2. Includes retry logic
3. Adds to beat schedule if periodic

### /implement-feature

**Description:** Implement complete feature
**Usage:** `/implement-feature {feature_name}`
**Actions:**
1. Reviews pending tasks in CLAUDE.md
2. Creates implementation plan
3. Implements all layers (DB, service, API)
4. Adds tests and documentation

### /debug-neon

**Description:** Debug Neon connection issues
**Usage:** `/debug-neon`
**Actions:**
1. Tests database connection
2. Checks environment variables
3. Verifies asyncpg driver
4. Provides quick fixes

### /add-qa-check

**Description:** Add new QA validation
**Usage:** `/add-qa-check {check_name}`
**Actions:**
1. Adds check to QualityControlService
2. Updates overall score calculation
3. Includes test cases

---

## Usage Guidelines

### When to Use Skills

**Always Use Skills For:**
- Creating new API endpoints → `/create-endpoint` or fastapi-endpoint.md
- Database operations → neon-database-operations.md
- QA pipeline work → quality-assurance-pipeline.md
- Background tasks → task-routing-celery.md
- Pricing features → dynamic-pricing.md

**Reference CLAUDE.md For:**
- Project overview and status
- Implemented vs pending features
- Architecture decisions
- Development commands

**Reference Context Docs For:**
- Detailed architecture → COMPLETE_SAAS_ARCHITECTURE.md
- Implementation patterns → BACKEND_IMPLEMENTATION_GUIDE.md
- Deployment → DEPLOYMENT_AND_BUSINESS_STRATEGY.md

### Best Practices

1. **Check CLAUDE.md First**
   - Understand project status
   - Review implemented features
   - Check pending tasks

2. **Use Appropriate Skill**
   - Match task to skill (endpoint → fastapi-endpoint.md)
   - Follow templates exactly
   - Include all required elements

3. **Follow DataScale Patterns**
   - Always enforce tenant isolation
   - Use async/await with SQLAlchemy
   - Include proper error handling
   - Add comprehensive logging

4. **Maintain Documentation**
   - Update CLAUDE.md when features complete
   - Add implementation docs for new features
   - Keep skills updated with new patterns

---

## Performance Optimization

### Context Loading

**Preload Strategy:**
```json
{
  "frequently_accessed": [
    "project_overview",
    "backend_implementation",
    "sqlalchemy_patterns"
  ],
  "preload_on_session_start": true
}
```

**On-Demand Loading:**
- Architecture docs loaded when discussing design
- Deployment docs loaded for infrastructure queries
- Skills loaded based on query patterns

### Cache Efficiency

**Hit Rate Optimization:**
- Primary contexts: 120-minute TTL
- Feature contexts: 60-minute TTL
- Skills: 60-minute TTL with pattern-based loading

**Storage:**
- Max cache size: 50 MB
- Compression enabled
- LRU eviction policy

### Session Learning

The caching system learns from usage patterns:
- Frequently accessed docs get higher priority
- Related contexts loaded together
- Query patterns trigger skill preloading

---

## Troubleshooting

### Skill Not Loading

**Issue:** Skill pattern not recognized
**Solution:** Check `.claude/cache_config.json` context hints

### Outdated Context

**Issue:** Using old project information
**Solution:**
- CLAUDE.md auto-invalidates on file change
- Manually clear cache if needed

### Missing Pattern

**Issue:** No skill matches your task
**Solution:**
- Check if similar skill exists
- Reference CLAUDE.md directly
- Request new skill creation

---

## Maintenance

### Adding New Skills

1. Create skill file in `.claude/skills/{name}.md`
2. Add to `mcp_resources.json`
3. Update `cache_config.json` with triggers
4. Create slash command if needed
5. Update this guide

### Updating Existing Skills

1. Edit skill markdown file
2. Update version in skill header
3. Test with sample queries
4. Document breaking changes

### Cache Tuning

Monitor cache performance:
- Hit rate should be >80%
- Average load time <100ms
- Memory usage <50MB

Adjust TTL based on usage patterns.

---

## Quick Reference

### File Locations

```
.claude/
├── mcp_resources.json          # MCP resource configuration
├── cache_config.json            # Caching strategy
├── SKILLS_AND_MCP_GUIDE.md     # This guide
├── commands/                    # Slash commands
│   ├── create-endpoint.md
│   ├── create-migration.md
│   ├── create-celery-task.md
│   ├── implement-feature.md
│   ├── debug-neon.md
│   └── add-qa-check.md
├── skills/                      # Custom skills
│   ├── fastapi-endpoint.md
│   ├── neon-database-operations.md
│   ├── quality-assurance-pipeline.md
│   ├── task-routing-celery.md
│   └── dynamic-pricing.md
├── context/                     # Project documentation
│   ├── COMPLETE_SAAS_ARCHITECTURE.md
│   ├── BACKEND_IMPLEMENTATION_GUIDE.md
│   ├── DEPLOYMENT_AND_BUSINESS_STRATEGY.md
│   └── Quick_Start_Guide.md
└── rules/                       # Development rules
    ├── SQLALCHEMY.md
    └── neon-python-guide.md
```

### Common Commands

```bash
# Reference a skill
"Use the FastAPI endpoint creation skill to create {resource}"

# Execute slash command
/create-endpoint users
/create-migration add_new_field
/implement-feature task-8-security

# Debug issues
/debug-neon

# Add QA check
/add-qa-check image-quality
```

---

## Support

For issues or questions:
1. Check this guide
2. Review CLAUDE.md
3. Reference specific skill documentation
4. Check context docs in `.claude/context/`

---

**Version History:**
- v1.0.0 (2024) - Initial release with 5 skills, 6 slash commands, smart caching
