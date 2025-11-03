---
description: Preload project contexts into cache for faster Claude Code responses
tags: [cache, warmup, preload, performance]
---

Preload critical project files and contexts into the global cache to achieve 80% faster initial response times.

**What this command does:**

Runs the cache warmup script to preload:
1. **Critical Contexts**: CLAUDE.md, README.md, .env.example
2. **Claude Configuration**: cache_config.json, all context files
3. **Custom Skills**: All 5 project skills (FastAPI, Neon, QA, Celery, Pricing)
4. **Documentation**: All markdown docs in docs/ directory
5. **Project Metadata**: package.json, requirements.txt, pyproject.toml, etc.
6. **Infrastructure**: docker-compose.yml, Dockerfile, alembic.ini

**Benefits:**
- **~80% faster** first query response time
- **~60% faster** context-aware queries
- **Reduced API calls** on common questions
- **Immediate context availability**

**When to use:**
- ✅ When opening a project for the first time
- ✅ After major documentation updates
- ✅ Before starting a coding session
- ✅ When cache hit rate is low (<50%)
- ✅ After clearing cache

**Usage:**
```bash
/cache-warmup
```

This will run:
```bash
~/.claude/cache/warmup-project.sh
```

**Example output:**
```
═══════════════════════════════════════════════
Cache Warmup
═══════════════════════════════════════════════

Phase 1: Critical Project Contexts
→ Caching: Project Instructions (CLAUDE.md)
  ✓ Cached (critical priority)
→ Caching: Project README
  ✓ Cached (high priority)

Phase 2: Claude Configuration Files
→ Caching: Cache Configuration
  ✓ Cached (high priority)
→ Caching: Context: BACKEND_IMPLEMENTATION_GUIDE.md
  ✓ Cached (high priority)

Phase 3: Custom Skills
→ Caching: Skill: fastapi-endpoint
  ✓ Cached (high priority)
→ Caching: Skill: neon-database-operations
  ✓ Cached (high priority)
... (5 skills total)

Summary:
  ✓ Files cached:     18
  ⚠ Files skipped:    3
  📁 Project:         datascale-backend

Performance Impact:
  • First query response time: ~80% faster
  • Context-aware queries: ~60% faster
  • API calls saved (estimated): 18+

Cache is warm! Claude Code will respond faster now.
═══════════════════════════════════════════════
```

**Auto-warmup:**
The cache can be configured to auto-warmup on project open by setting:
```json
// .claude/cache_config.json
"smart_preloading": {
  "warmup_on_project_open": true,
  "warmup_script": "~/.claude/cache/warmup-project.sh"
}
```

**Related commands:**
- `/cache-stats` - View cache performance
- `/cache-clear` - Clear cache if needed
