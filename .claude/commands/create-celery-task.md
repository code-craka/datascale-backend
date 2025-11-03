---
description: Create a new Celery background task
tags: [celery, background, task, worker]
---

Create a new Celery background task for async processing.

**Requirements:**
1. Review the task routing & Celery skill at `.claude/skills/task-routing-celery.md`
2. Create task in `app/workers/tasks.py`
3. Use sync database session (SessionLocal)
4. Include retry logic for transient failures
5. Add to beat schedule if periodic task

**Task Template:**
```python
from app.workers.celery_app import celery_app
from app.db.session import SessionLocal

@celery_app.task(
    bind=True,
    name="task_name",
    max_retries=3
)
def my_background_task(self, arg1: str, arg2: int):
    """Task description"""
    db = SessionLocal()
    try:
        # Do work
        result = process_something(arg1, arg2, db)

        # Retry on failure
        if not result:
            raise self.retry(countdown=300, max_retries=3)

        return {"status": "success", "result": result}
    except Exception as e:
        # Retry with exponential backoff
        raise self.retry(exc=e, countdown=60 * (2 ** self.request.retries))
    finally:
        db.close()
```

**For Periodic Tasks:**
Add to `celery_app.conf.beat_schedule` in `app/workers/celery_app.py`:
```python
'task-name': {
    'task': 'app.workers.tasks.my_background_task',
    'schedule': crontab(hour=2, minute=0),  # Or interval in seconds
}
```

**Testing:**
```python
# Call synchronously for testing
result = my_background_task.apply(args=['arg1', 123])

# Call async in production
my_background_task.delay('arg1', 123)
```
