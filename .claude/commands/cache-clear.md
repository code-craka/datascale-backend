---
description: Clear cache entries with various scopes
tags: [cache, clear, cleanup, maintenance]
---

Clear cache entries from the global Claude Code cache with fine-grained control.

**What this command does:**

Provides manual cache management with multiple clearing scopes:
- Clear all cache (requires confirmation)
- Clear only expired entries
- Clear old entries (>30 days)
- Clear specific category
- Clear specific project

**Available Scopes:**

1. **`expired`** - Clear only entries past their TTL (recommended)
2. **`old`** - Clear entries not accessed in 30 days
3. **`all`** - Clear entire cache (requires confirmation)
4. **`category <name>`** - Clear specific category (e.g., "database", "api")
5. **`project <name>`** - Clear specific project cache

**Usage:**

Clear expired entries only (safe):
```bash
/cache-clear expired
```

Clear old entries (>30 days):
```bash
/cache-clear old
```

Clear specific category:
```bash
/cache-clear category database
```

Clear specific project:
```bash
/cache-clear project datascale-backend
```

Clear all cache (with confirmation):
```bash
/cache-clear all
```

**When to clear cache:**

✅ **Clear expired** (recommended):
- After major code changes
- When cache_config.json TTL updated
- Regular maintenance

✅ **Clear old**:
- Monthly cleanup
- When cache size is large
- Remove stale entries

⚠️ **Clear category/project**:
- After refactoring specific area
- When context has changed significantly
- Troubleshooting cache issues

❌ **Clear all** (avoid unless necessary):
- Fresh start needed
- Debugging cache corruption
- Before major project pivot

**Impact:**

- Cleared entries will be re-fetched from API on next query
- May temporarily reduce hit rate and increase API costs
- Cache will rebuild naturally with usage
- Expired entries don't count toward hit rate anyway

**Example output:**

```bash
$ cache-clear.sh expired

═══════════════════════════════════════════════
Cache Control
═══════════════════════════════════════════════

Clearing expired entries...
✓ Deleted 23 expired entries

$ cache-clear.sh category database

═══════════════════════════════════════════════
Cache Control
═══════════════════════════════════════════════

✓ Deleted 15 entries from category 'database'

$ cache-clear.sh all

═══════════════════════════════════════════════
Cache Control
═══════════════════════════════════════════════

⚠️  WARNING: This will delete ALL cache entries!
Are you sure? (yes/no): yes
✓ All cache cleared
```

**Additional commands:**

View cache before clearing:
```bash
~/.claude/cache/cache-control.sh view [category]
```

Export cache before clearing:
```bash
~/.claude/cache/cache-control.sh export backup.json
```

Optimize database after clearing:
```bash
~/.claude/cache/cache-control.sh vacuum
```

**Best Practices:**

1. **Before clearing**: Check cache stats to see what you're clearing
2. **Regular maintenance**: Clear expired entries weekly
3. **Backup**: Export cache before major cleanup
4. **Rebuild**: Run cache-warmup after clearing all cache
5. **Monitor**: Check hit rate after clearing to ensure cache rebuilds

**Related commands:**
- `/cache-stats` - View what's in cache before clearing
- `/cache-warmup` - Rebuild cache after clearing
