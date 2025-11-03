---
description: Create a new FastAPI endpoint with tenant isolation and proper error handling
tags: [endpoint, api, fastapi]
---

Create a new FastAPI endpoint following the DataScale backend patterns.

**Requirements:**
1. Use the FastAPI endpoint creation skill located at `.claude/skills/fastapi-endpoint.md`
2. Implement full CRUD operations (Create, List, Get, Update, Delete)
3. Include tenant isolation with `enforce_tenant_isolation()`
4. Add proper error handling with custom exceptions
5. Use async/await with SQLAlchemy AsyncSession
6. Define Pydantic schemas for request/response
7. Add the router to `app/api/v1/__init__.py`

**Files to create/modify:**
- `app/api/v1/{resource}.py` - Router implementation
- `app/schemas/{resource}.py` - Pydantic schemas
- `app/models/{resource}.py` - SQLAlchemy model (if needed)

**Testing:**
After creation, test with proper tenant headers:
```bash
curl -X POST http://localhost:8000/api/v1/{resource} \
  -H "X-Tenant-ID: {tenant_id}" \
  -H "Authorization: Bearer {token}" \
  -H "Content-Type: application/json" \
  -d '{"field": "value"}'
```
