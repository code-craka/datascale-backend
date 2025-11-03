---
description: Debug Neon PostgreSQL connection issues
tags: [debug, neon, database, connection]
---

Debug and fix Neon PostgreSQL connection issues.

**Common Issues:**

1. **SSL Connection Error**
   - Check DATABASE_URL uses `postgresql+asyncpg://` (NOT `postgresql://`)
   - Use `ssl=require` parameter (NOT `sslmode=require`)
   - Verify format: `postgresql+asyncpg://user:pass@host/db?ssl=require`

2. **Environment Variable Override**
   - Shell env vars override .env files
   - Run: `unset DATABASE_URL` before starting
   - Or use the start.sh script: `./start.sh`

3. **Wrong Driver Error**
   - Error: "The loaded 'psycopg2' is not async"
   - Solution: Ensure `postgresql+asyncpg://` prefix

4. **Connection Pool Issues**
   - Verify `pool_pre_ping=True` in engine creation
   - Check pool_size and max_overflow settings
   - Review `.claude/rules/neon-python-guide.md`

**Debugging Steps:**
1. Test connection with:
   ```bash
   python test_neon_connection.py
   ```

2. Check environment:
   ```bash
   echo $DATABASE_URL
   cat .env | grep DATABASE_URL
   ```

3. Verify asyncpg driver:
   ```bash
   pip show asyncpg
   ```

4. Check Neon dashboard for connection limits

5. Review app/db/session.py configuration

**Quick Fix:**
```bash
# Unset conflicting env var
unset DATABASE_URL

# Start with script
./start.sh

# Or manually
uvicorn app.main:app --reload
```
