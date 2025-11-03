---
description: Show global cache statistics and performance metrics
tags: [cache, statistics, performance, cost]
---

Show comprehensive cache statistics and cost savings from the global Claude Code cache.

**What this command does:**

Runs the global cache statistics dashboard to display:
- Total cache entries and database size
- Cache hit rate and performance metrics
- API cost savings (estimated)
- Top cached categories and queries
- Recent cache activity
- Cache health status
- Cleanup recommendations

**Output includes:**

1. **Cache Overview**: Total entries, database size, projects, categories
2. **Performance Metrics**: Hit rate, total requests, hits vs misses
3. **Cost Savings**: Estimated API calls prevented and $ saved
4. **Top Categories**: Most frequently cached query types
5. **Most Accessed**: Popular cached queries
6. **Recent Activity**: Last 24 hours of cache usage
7. **Cache Health**: PostgreSQL, Redis, and Mem0 status
8. **Maintenance**: Expired entries and cleanup suggestions

**Usage:**
```bash
/cache-stats
```

**Script location:**
```bash
~/.claude/cache/cache-stats.sh
```

**Example output:**
```
═══════════════════════════════════════════════
Cache Overview:
  Total Cache Entries:     147
  Cache Database Size:     2.3 MB
  Projects Cached:         5
  Query Categories:        8

Performance Metrics:
  Total Requests:          523
  Cache Hits:              389 (74.4%)
  Cache Misses:            134 (25.6%)

Cost Savings:
  API Calls Prevented:     389
  Estimated Savings:       $7.78
  Would Have Cost:         $10.46
  Cost Efficiency:         74.4%
═══════════════════════════════════════════════
```

**Related commands:**
- `/cache-warmup` - Preload cache for faster responses
- `/cache-clear` - Clear cache entries
