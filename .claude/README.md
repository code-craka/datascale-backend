# .claude Directory - DataScale Backend

This directory contains Claude Code optimization resources including custom skills, MCP resources, caching strategies, and slash commands.

## Quick Start

### Available Skills

Located in `.claude/skills/`:

1. **fastapi-endpoint.md** - Create REST API endpoints with tenant isolation
2. **neon-database-operations.md** - Database operations with Neon PostgreSQL
3. **quality-assurance-pipeline.md** - Implement QA checks and reviews
4. **task-routing-celery.md** - Background tasks and intelligent routing
5. **dynamic-pricing.md** - Multi-factor pricing calculations

### Slash Commands

Located in `.claude/commands/`:

- `/create-endpoint` - Create new FastAPI endpoint
- `/create-migration` - Create database migration
- `/create-celery-task` - Create background task
- `/implement-feature` - Implement complete feature
- `/debug-neon` - Debug Neon connection issues
- `/add-qa-check` - Add QA validation check

### Key Documentation

- **SKILLS_AND_MCP_GUIDE.md** - Complete guide to skills, MCP resources, and caching
- **mcp_resources.json** - MCP resource configuration
- **cache_config.json** - Caching strategy and context hints
- **settings.local.json** - Local permissions

## How It Works

### 1. MCP Resources
Structured access to project documentation with smart loading based on query patterns.

### 2. Custom Skills
Implementation templates for common tasks following DataScale patterns.

### 3. Caching Strategy
Intelligent caching with:
- 4-tier priority system (Critical → Low)
- Context hints for auto-loading
- Smart session learning
- Automatic invalidation

### 4. Slash Commands
Quick access to common development workflows.

## Usage Examples

### Creating an Endpoint
```bash
# Option 1: Use slash command
/create-endpoint notifications

# Option 2: Reference skill directly
"Create a notifications endpoint using the FastAPI skill"
```

### Working with Database
```bash
# Create migration
/create-migration add_notification_preferences

# Reference database skill
"Create a User model with JSONB preferences field"
```

### Implementing Features
```bash
# Implement pending feature
/implement-feature task-8-security

# With context
"Implement rate limiting using Redis as described in Task 8"
```

## File Structure

```
.claude/
├── README.md                    # This file
├── SKILLS_AND_MCP_GUIDE.md     # Complete guide
├── mcp_resources.json           # MCP configuration
├── cache_config.json            # Caching strategy
├── settings.local.json          # Local settings
├── commands/                    # Slash commands (6 files)
├── skills/                      # Custom skills (5 files)
├── context/                     # Project docs (4 files)
└── rules/                       # Development rules (3 files)
```

## Cache Performance

**Expected Performance:**
- Cache hit rate: >80%
- Average load time: <100ms
- Memory usage: <50MB
- Primary contexts preloaded

**Cache Tiers:**
- Critical (120 min): CLAUDE.md, core patterns
- High (90 min): Implementation guides
- Medium (60 min): Skills
- Low (45 min): Reference docs

## Context Auto-Loading

Query patterns trigger automatic skill loading:

| Your Query Contains | Auto-Loads |
|---------------------|------------|
| endpoint, api, route | fastapi-endpoint.md |
| database, query, migration | neon-database-operations.md |
| quality, qa, review | quality-assurance-pipeline.md |
| celery, background, queue | task-routing-celery.md |
| pricing, cost, payment | dynamic-pricing.md |

## Best Practices

1. **Check CLAUDE.md first** for project status
2. **Use appropriate skill** for implementation tasks
3. **Reference slash commands** for common workflows
4. **Follow DataScale patterns** in all implementations
5. **Update documentation** when adding features

## Critical Patterns to Remember

### Tenant Isolation
```python
await enforce_tenant_isolation(current_tenant, resource.tenant_id)
```

### Neon Connection
```python
DATABASE_URL = "postgresql+asyncpg://user:pass@host/db?ssl=require"
```

### Async Database
```python
async with AsyncSession(engine) as session:
    result = await session.execute(select(Model).where(...))
```

### Celery Tasks
```python
@celery_app.task(bind=True, max_retries=3)
def my_task(self, arg):
    db = SessionLocal()  # Sync session for Celery
    try:
        # work
    finally:
        db.close()
```

## Troubleshooting

**Skill not loading?**
- Check cache_config.json for triggers
- Verify file exists in .claude/skills/

**Outdated context?**
- CLAUDE.md auto-invalidates on changes
- Clear cache manually if needed

**Connection issues?**
- Use /debug-neon command
- Check neon-database-operations.md skill

## Maintenance

**Adding New Skills:**
1. Create in .claude/skills/
2. Add to mcp_resources.json
3. Update cache_config.json triggers
4. Create slash command (optional)
5. Update SKILLS_AND_MCP_GUIDE.md

**Updating Documentation:**
1. Edit relevant files
2. Update version numbers
3. Test with sample queries
4. Commit changes

## Support Resources

- **Full Guide**: SKILLS_AND_MCP_GUIDE.md
- **Project Overview**: ../CLAUDE.md
- **Architecture**: context/COMPLETE_SAAS_ARCHITECTURE.md
- **Implementation**: context/BACKEND_IMPLEMENTATION_GUIDE.md
- **Database**: rules/SQLALCHEMY.md

## Version

**Current Version:** 1.0.0
**Last Updated:** 2024
**Skills Count:** 5
**Commands Count:** 6
**Resources Count:** 8

---

For detailed information, see **SKILLS_AND_MCP_GUIDE.md**
