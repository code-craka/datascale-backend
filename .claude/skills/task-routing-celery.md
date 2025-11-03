# Task Routing & Celery Background Tasks Skill

## Purpose
Implement intelligent task routing with Redis queues and Celery background workers for the DataScale platform.

## When to Use
- Creating background tasks
- Implementing task queues
- Setting up periodic tasks
- Real-time task assignment

## Task Routing Architecture

### Priority Calculation
```python
# Priority formula
priority = base_priority + tier_weight + sla_urgency

tier_weights = {
    'enterprise': 10,
    'startup': 5,
    'academic': 1
}

# SLA urgency calculation
def calculate_sla_urgency(deadline: datetime) -> int:
    time_remaining = (deadline - datetime.utcnow()).total_seconds() / 3600  # hours

    if time_remaining < 24:
        return 20  # Critical
    elif time_remaining < 72:
        return 10  # High
    else:
        return 0   # Normal
```

### Redis Queue Management

```python
from redis import Redis
from typing import Optional
import json

class TaskQueueManager:
    """Manage task queue with Redis sorted sets"""

    def __init__(self, redis_client: Redis):
        self.redis = redis_client
        self.queue_key = "task_queue:pending"

    async def enqueue_task(
        self,
        task_id: str,
        priority: float,
        metadata: dict
    ):
        """
        Add task to priority queue.

        Args:
            task_id: UUID of task
            priority: Calculated priority score (higher = more urgent)
            metadata: Additional task info for quick access
        """
        # Store task metadata
        self.redis.hset(
            f"task_meta:{task_id}",
            mapping={
                "priority": priority,
                "metadata": json.dumps(metadata),
                "enqueued_at": datetime.utcnow().isoformat()
            }
        )

        # Add to sorted set (score = priority, member = task_id)
        self.redis.zadd(
            self.queue_key,
            {task_id: priority},
            nx=True  # Only add if not exists
        )

    async def dequeue_task(self) -> Optional[dict]:
        """
        Get highest priority task from queue.

        Returns:
            {
                "task_id": str,
                "priority": float,
                "metadata": dict
            }
        """
        # Get highest priority task (ZREVRANGE gets highest scores first)
        result = self.redis.zrevrange(
            self.queue_key,
            0, 0,  # Get top 1
            withscores=True
        )

        if not result:
            return None

        task_id, priority = result[0]
        task_id = task_id.decode('utf-8')

        # Get metadata
        meta = self.redis.hgetall(f"task_meta:{task_id}")
        metadata = json.loads(meta.get(b'metadata', b'{}').decode('utf-8'))

        # Remove from queue
        self.redis.zrem(self.queue_key, task_id)

        return {
            "task_id": task_id,
            "priority": priority,
            "metadata": metadata
        }

    async def get_queue_size(self) -> int:
        """Get number of tasks in queue"""
        return self.redis.zcard(self.queue_key)

    async def remove_task(self, task_id: str):
        """Remove task from queue"""
        self.redis.zrem(self.queue_key, task_id)
        self.redis.delete(f"task_meta:{task_id}")
```

## Task Assignment Service

```python
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_, func
from app.models.task import Task, TaskStatus
from app.models.user import User
from typing import Optional

class TaskAssignmentService:
    """Service for intelligent task assignment"""

    def __init__(self, db: AsyncSession, queue_manager: TaskQueueManager):
        self.db = db
        self.queue = queue_manager

    async def assign_task_from_queue(
        self,
        annotator_id: Optional[UUID] = None
    ) -> Optional[Task]:
        """
        Assign highest priority task to annotator.

        Args:
            annotator_id: Specific annotator, or auto-select if None

        Returns:
            Assigned task or None if no suitable task
        """
        # Get task from queue
        queue_item = await self.queue.dequeue_task()
        if not queue_item:
            return None

        task = await self.db.get(Task, queue_item['task_id'])
        if not task or task.status != TaskStatus.PENDING:
            return None

        # Find suitable annotator
        if not annotator_id:
            annotator = await self._find_best_annotator(task)
            if not annotator:
                # Re-queue task if no annotator available
                await self.queue.enqueue_task(
                    str(task.id),
                    queue_item['priority'],
                    queue_item['metadata']
                )
                return None
            annotator_id = annotator.id

        # Assign task
        task.assigned_to = annotator_id
        task.status = TaskStatus.IN_PROGRESS
        task.assigned_at = datetime.utcnow()

        await self.db.commit()
        await self.db.refresh(task)

        # Notify annotator via WebSocket
        from app.websockets.manager import notify_user
        await notify_user(
            annotator_id,
            {
                "type": "task_assigned",
                "task_id": str(task.id),
                "priority": queue_item['priority']
            }
        )

        return task

    async def _find_best_annotator(self, task: Task) -> Optional[User]:
        """
        Find best available annotator for task.

        Selection criteria:
        1. Has required skills
        2. Has capacity (< 5 active tasks)
        3. Highest accuracy for task type
        4. Lowest current workload
        """
        # Subquery: count active tasks per user
        active_tasks_subquery = (
            select(
                Task.assigned_to,
                func.count(Task.id).label('active_count')
            )
            .where(Task.status.in_([TaskStatus.IN_PROGRESS, TaskStatus.IN_REVIEW]))
            .group_by(Task.assigned_to)
            .subquery()
        )

        # Find qualified annotators
        result = await self.db.execute(
            select(User)
            .outerjoin(
                active_tasks_subquery,
                User.id == active_tasks_subquery.c.assigned_to
            )
            .where(
                and_(
                    User.role == "annotator",
                    User.is_active == True,
                    User.skills.contains(task.required_skills),  # JSONB contains
                    func.coalesce(active_tasks_subquery.c.active_count, 0) < 5
                )
            )
            .order_by(
                # Order by workload (fewer tasks first)
                func.coalesce(active_tasks_subquery.c.active_count, 0),
                # Then by accuracy (higher first)
                User.accuracy.desc()
            )
            .limit(1)
        )

        return result.scalar_one_or_none()

    async def calculate_task_priority(self, task: Task) -> float:
        """Calculate priority score for task"""
        from app.models.tenant import Tenant
        from app.models.project import Project

        # Get project and tenant
        project = await self.db.get(Project, task.project_id)
        tenant = await self.db.get(Tenant, project.tenant_id)

        # Base priority
        priority = task.base_priority or 1

        # Tier weight
        tier_weights = {
            'enterprise': 10,
            'startup': 5,
            'academic': 1
        }
        priority += tier_weights.get(tenant.tier, 0)

        # SLA urgency
        if project.deadline:
            time_remaining = (project.deadline - datetime.utcnow()).total_seconds() / 3600
            if time_remaining < 24:
                priority += 20
            elif time_remaining < 72:
                priority += 10

        return priority
```

## Celery Configuration

```python
# app/workers/celery_app.py
from celery import Celery
from celery.schedules import crontab
from app.config import settings

celery_app = Celery(
    "datascale",
    broker=settings.CELERY_BROKER_URL,
    backend=settings.CELERY_RESULT_BACKEND
)

celery_app.conf.update(
    task_serializer='json',
    accept_content=['json'],
    result_serializer='json',
    timezone='UTC',
    enable_utc=True,
    task_track_started=True,
    task_time_limit=3600,  # 1 hour max
    worker_prefetch_multiplier=4,
    worker_max_tasks_per_child=1000,
)

# Periodic tasks schedule
celery_app.conf.beat_schedule = {
    'process-task-queue': {
        'task': 'app.workers.tasks.process_task_queue',
        'schedule': 10.0,  # Every 10 seconds
    },
    'check-abandoned-tasks': {
        'task': 'app.workers.tasks.check_abandoned_tasks',
        'schedule': 3600.0,  # Every hour
    },
    'update-annotator-stats': {
        'task': 'app.workers.tasks.update_annotator_stats',
        'schedule': crontab(hour=2, minute=0),  # 2 AM daily
    },
}
```

## Celery Tasks

```python
# app/workers/tasks.py
from app.workers.celery_app import celery_app
from app.db.session import SessionLocal
from app.services.task_assignment import TaskAssignmentService
from redis import Redis

@celery_app.task(
    bind=True,
    name="process_task_queue",
    max_retries=3
)
def process_task_queue(self):
    """
    Process task queue and assign tasks.
    Runs every 10 seconds.
    """
    db = SessionLocal()
    redis_client = Redis.from_url(settings.REDIS_URL)

    try:
        queue_manager = TaskQueueManager(redis_client)
        assignment_service = TaskAssignmentService(db, queue_manager)

        # Process up to 10 tasks per run
        assigned_count = 0
        for _ in range(10):
            task = assignment_service.assign_task_from_queue()
            if task:
                assigned_count += 1
            else:
                break  # No more tasks or annotators available

        return {
            "status": "success",
            "assigned_count": assigned_count
        }
    except Exception as e:
        # Retry with exponential backoff
        raise self.retry(exc=e, countdown=60)
    finally:
        db.close()
        redis_client.close()

@celery_app.task(name="enqueue_task")
def enqueue_task(task_id: str):
    """
    Calculate priority and add task to queue.
    Called when new task is created.
    """
    db = SessionLocal()
    redis_client = Redis.from_url(settings.REDIS_URL)

    try:
        queue_manager = TaskQueueManager(redis_client)
        assignment_service = TaskAssignmentService(db, queue_manager)

        task = db.query(Task).get(task_id)
        if not task:
            return {"error": "Task not found"}

        # Calculate priority
        priority = assignment_service.calculate_task_priority(task)

        # Enqueue
        queue_manager.enqueue_task(
            task_id,
            priority,
            metadata={
                "project_id": str(task.project_id),
                "task_type": task.task_type,
                "required_skills": task.required_skills
            }
        )

        return {
            "status": "enqueued",
            "priority": priority
        }
    finally:
        db.close()
        redis_client.close()

@celery_app.task(name="check_abandoned_tasks")
def check_abandoned_tasks():
    """
    Check for tasks that have been in_progress too long.
    Runs every hour.
    """
    db = SessionLocal()

    try:
        # Find tasks in_progress > 24 hours
        cutoff = datetime.utcnow() - timedelta(hours=24)

        abandoned_tasks = db.query(Task).filter(
            and_(
                Task.status == TaskStatus.IN_PROGRESS,
                Task.assigned_at < cutoff
            )
        ).all()

        reassigned_count = 0
        for task in abandoned_tasks:
            # Log abandonment
            logger.warning(
                f"Task {task.id} abandoned by user {task.assigned_to}"
            )

            # Reset task
            task.status = TaskStatus.PENDING
            task.assigned_to = None
            task.assigned_at = None

            # Re-enqueue
            enqueue_task.delay(str(task.id))
            reassigned_count += 1

        db.commit()

        return {
            "status": "success",
            "reassigned_count": reassigned_count
        }
    finally:
        db.close()

@celery_app.task(
    bind=True,
    name="assign_task_now",
    max_retries=5
)
def assign_task_now(self, task_id: str, annotator_id: str = None):
    """
    Immediately assign specific task.
    Used for manual assignment or high-priority tasks.
    """
    db = SessionLocal()
    redis_client = Redis.from_url(settings.REDIS_URL)

    try:
        queue_manager = TaskQueueManager(redis_client)
        assignment_service = TaskAssignmentService(db, queue_manager)

        # Calculate priority first
        task = db.query(Task).get(task_id)
        if not task:
            return {"error": "Task not found"}

        priority = assignment_service.calculate_task_priority(task)

        # Enqueue with high priority
        queue_manager.enqueue_task(
            task_id,
            priority + 100,  # Boost priority
            metadata={"manual_assignment": True}
        )

        # Try to assign immediately
        assigned_task = assignment_service.assign_task_from_queue(
            annotator_id=annotator_id if annotator_id else None
        )

        if assigned_task:
            return {
                "status": "assigned",
                "task_id": str(assigned_task.id),
                "assigned_to": str(assigned_task.assigned_to)
            }
        else:
            # Retry if assignment failed
            raise self.retry(countdown=30)

    finally:
        db.close()
        redis_client.close()
```

## API Integration

```python
from fastapi import APIRouter, BackgroundTasks
from app.workers.tasks import enqueue_task, assign_task_now

router = APIRouter(prefix="/tasks", tags=["tasks"])

@router.post("/{task_id}/enqueue")
async def enqueue_task_endpoint(
    task_id: UUID,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Add task to assignment queue"""
    task = await db.get(Task, task_id)
    if not task:
        raise ResourceNotFoundException("Task")

    # Trigger Celery task
    enqueue_task.delay(str(task_id))

    return {
        "message": "Task enqueued for assignment",
        "task_id": str(task_id)
    }

@router.post("/{task_id}/assign-now")
async def assign_task_endpoint(
    task_id: UUID,
    annotator_id: Optional[UUID] = None,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Immediately assign task"""
    task = await db.get(Task, task_id)
    if not task:
        raise ResourceNotFoundException("Task")

    # Trigger immediate assignment
    result = assign_task_now.delay(
        str(task_id),
        str(annotator_id) if annotator_id else None
    )

    return {
        "message": "Assignment in progress",
        "task_id": str(task_id),
        "celery_task_id": result.id
    }
```

## Testing Celery Tasks

```python
import pytest
from app.workers.tasks import process_task_queue

@pytest.mark.celery
def test_task_queue_processing(celery_worker, test_db, redis_client):
    """Test queue processing"""
    # Create tasks
    task1 = Task(priority=10, status=TaskStatus.PENDING)
    task2 = Task(priority=20, status=TaskStatus.PENDING)

    test_db.add_all([task1, task2])
    test_db.commit()

    # Enqueue
    queue = TaskQueueManager(redis_client)
    queue.enqueue_task(str(task1.id), 10, {})
    queue.enqueue_task(str(task2.id), 20, {})

    # Process queue
    result = process_task_queue.delay()
    result.get(timeout=10)

    # Verify higher priority task assigned first
    test_db.refresh(task2)
    assert task2.status == TaskStatus.IN_PROGRESS
```

## Running Celery Workers

```bash
# Start worker
celery -A app.workers.celery_app worker --loglevel=info

# Start beat (periodic tasks)
celery -A app.workers.celery_app beat --loglevel=info

# Combined (development only)
celery -A app.workers.celery_app worker --beat --loglevel=info

# Monitor tasks
celery -A app.workers.celery_app flower
```
