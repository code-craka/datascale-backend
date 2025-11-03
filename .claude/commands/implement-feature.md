---
description: Implement a complete feature from the pending tasks list
tags: [feature, implementation, development]
---

Implement a complete feature from the DataScale backend pending tasks.

**Process:**
1. Review CLAUDE.md for pending tasks and requirements
2. Check relevant implementation documentation:
   - `.claude/context/BACKEND_IMPLEMENTATION_GUIDE.md` - Code patterns
   - `.claude/context/COMPLETE_SAAS_ARCHITECTURE.md` - System architecture
3. Create implementation plan with todos
4. Follow DataScale patterns:
   - FastAPI endpoints with tenant isolation
   - Async SQLAlchemy for database
   - Service layer for business logic
   - Celery for background tasks
   - WebSocket for real-time notifications
5. Create database migrations if needed
6. Add API documentation
7. Write tests

**Current Pending Features:**
- Task 8: Data Isolation & Security (RLS, rate limiting, file security)
- Task 9: Admin Analytics Dashboard (platform stats, revenue analytics)
- Task 10: API Documentation & Testing (test suite, enhanced docs)

**Implementation Checklist:**
- [ ] Database models and migrations
- [ ] Pydantic schemas
- [ ] Service layer logic
- [ ] API endpoints with tenant isolation
- [ ] Celery background tasks (if needed)
- [ ] WebSocket notifications (if needed)
- [ ] Error handling and validation
- [ ] API documentation
- [ ] Unit and integration tests
- [ ] Update CLAUDE.md when complete
