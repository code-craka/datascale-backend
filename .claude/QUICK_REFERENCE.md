# DataScale Backend - Quick Reference Card

## 🎯 When You Need To...

### Create an API Endpoint
```bash
/create-endpoint {resource_name}
# OR
"Create a {resource} endpoint using the FastAPI skill"
```
**Skill:** `.claude/skills/fastapi-endpoint.md`

### Work with Database
```bash
/create-migration {description}
# OR
"Query JSONB field using Neon database skill"
```
**Skill:** `.claude/skills/neon-database-operations.md`

### Add Quality Checks
```bash
/add-qa-check {check_name}
# OR
"Add validation to QA pipeline"
```
**Skill:** `.claude/skills/quality-assurance-pipeline.md`

### Create Background Task
```bash
/create-celery-task {task_name}
# OR
"Create Celery task for background processing"
```
**Skill:** `.claude/skills/task-routing-celery.md`

### Calculate Pricing
```
"Calculate task price using dynamic pricing skill"
"Estimate project cost with volume discount"
```
**Skill:** `.claude/skills/dynamic-pricing.md`

### Debug Connection
```bash
/debug-neon
```

### Implement Full Feature
```bash
/implement-feature task-8-security
```

---

## 🔑 Critical Patterns

### Tenant Isolation (ALWAYS USE)
```python
await enforce_tenant_isolation(current_tenant, resource.tenant_id)
```

### Neon Connection (EXACT FORMAT)
```python
DATABASE_URL = "postgresql+asyncpg://user:pass@host/db?ssl=require"
#              ^^^^^^^^^^^^^^^^^^^^                    ^^^^^^^^^^
#              Must use asyncpg                        ssl NOT sslmode
```

### Async Database Query
```python
result = await db.execute(select(Model).where(Model.id == id))
resource = result.scalar_one_or_none()
```

### JSONB Query
```python
# Query JSONB field
.where(Model.data['key'].astext == 'value')

# Array contains
.where(Model.skills.contains(['skill1', 'skill2']))
```

### Celery Task
```python
@celery_app.task(bind=True, max_retries=3)
def my_task(self, arg):
    db = SessionLocal()  # Sync for Celery
    try:
        # work
    finally:
        db.close()
```

---

## 📁 File Locations

| Need | Location |
|------|----------|
| Project status | `CLAUDE.md` |
| Quick reference | `.claude/README.md` |
| Full guide | `.claude/SKILLS_AND_MCP_GUIDE.md` |
| Skills | `.claude/skills/*.md` |
| Commands | `.claude/commands/*.md` |
| Architecture | `.claude/context/COMPLETE_SAAS_ARCHITECTURE.md` |
| Patterns | `.claude/context/BACKEND_IMPLEMENTATION_GUIDE.md` |
| SQLAlchemy | `.claude/rules/SQLALCHEMY.md` |

---

## 🚀 Auto-Loading Triggers

| Say This | Loads This |
|----------|------------|
| endpoint, api, route | fastapi-endpoint.md |
| database, query, migration | neon-database-operations.md |
| quality, qa, review | quality-assurance-pipeline.md |
| celery, background, queue | task-routing-celery.md |
| pricing, cost, payment | dynamic-pricing.md |

---

## ✅ Before Committing

- [ ] Tenant isolation enforced?
- [ ] Async/await used correctly?
- [ ] Error handling included?
- [ ] Tests written?
- [ ] CLAUDE.md updated?

---

## 🆘 Common Issues

**Can't connect to DB?** → `/debug-neon`

**Circular import?** → Check model imports in `alembic/env.py`

**Wrong database?** → `unset DATABASE_URL` then restart

**Skill not loading?** → Check `.claude/cache_config.json`

---

## 📊 Project Status

Check `CLAUDE.md` for:
- ✅ Implemented features
- ❌ Pending tasks
- 🔄 Current priorities

**Implemented:**
- Task 1: Intelligent Task Routing
- Task 2: Quality Assurance Pipeline
- Task 3: Dynamic Pricing Engine
- Task 6: Workforce Management
- Task 7: Failure Recovery System

**Pending:**
- Task 8: Data Isolation & Security
- Task 9: Admin Analytics Dashboard
- Task 10: API Documentation & Testing

---

## 💡 Pro Tips

1. **Start with CLAUDE.md** - Know what's implemented
2. **Use slash commands** - Faster than typing
3. **Let auto-loading work** - Just ask naturally
4. **Follow the patterns** - Skills have exact templates
5. **Check the guide** - SKILLS_AND_MCP_GUIDE.md has details

---

**Version:** 1.0.0 | **Skills:** 5 | **Commands:** 6
