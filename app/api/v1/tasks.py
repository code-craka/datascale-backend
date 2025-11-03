from fastapi import APIRouter, Depends, Query, BackgroundTasks
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from typing import List, Optional
from uuid import UUID
import logging

from app.db.session import get_db
from app.models.task import Task
from app.models.user import User
from app.models.tenant import Tenant
from app.schemas.task import (
    TaskCreate,
    TaskResponse,
    TaskUpdate,
    TaskEnqueueRequest,
    TaskAssignmentResponse,
    AnnotatorInfo
)
from app.core.tenant import get_current_tenant, enforce_tenant_isolation
from app.core.exceptions import ResourceNotFoundException, ValidationException
from app.api.deps import get_current_user
from app.services.task_routing import TaskRouter
from app.services.redis_queue import redis_queue_manager
from app.workers.tasks import assign_task_to_annotator as assign_task_worker

logger = logging.getLogger(__name__)

router = APIRouter()


@router.post("/", response_model=TaskResponse, status_code=201)
async def create_task(
    task: TaskCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    current_tenant: Tenant = Depends(get_current_tenant)
):
    """Create a new task"""
    new_task = Task(
        project_id=task.project_id,
        tenant_id=current_tenant.id,
        task_type=task.task_type,
        task_data=task.task_data,
        priority=task.priority,
        status='pending'
    )

    db.add(new_task)
    await db.commit()
    await db.refresh(new_task)

    return new_task


@router.get("/", response_model=List[TaskResponse])
async def list_tasks(
    project_id: Optional[UUID] = None,
    status: Optional[str] = None,
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    current_tenant: Tenant = Depends(get_current_tenant)
):
    """List tasks"""
    query = select(Task).where(Task.tenant_id == current_tenant.id)

    if project_id:
        query = query.where(Task.project_id == project_id)

    if status:
        query = query.where(Task.status == status)

    query = query.offset(skip).limit(limit)
    result = await db.execute(query)
    tasks = result.scalars().all()

    return tasks


@router.get("/{task_id}", response_model=TaskResponse)
async def get_task(
    task_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    current_tenant: Tenant = Depends(get_current_tenant)
):
    """Get task details"""
    result = await db.execute(
        select(Task).where(Task.id == task_id)
    )
    task = result.scalar_one_or_none()

    if not task:
        raise ResourceNotFoundException("Task")

    await enforce_tenant_isolation(current_tenant, task.tenant_id)

    return task


@router.put("/{task_id}", response_model=TaskResponse)
async def update_task(
    task_id: UUID,
    task_update: TaskUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    current_tenant: Tenant = Depends(get_current_tenant)
):
    """Update task"""
    result = await db.execute(
        select(Task).where(Task.id == task_id)
    )
    task = result.scalar_one_or_none()

    if not task:
        raise ResourceNotFoundException("Task")

    await enforce_tenant_isolation(current_tenant, task.tenant_id)

    # Update fields
    update_data = task_update.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(task, field, value)

    await db.commit()
    await db.refresh(task)

    return task


@router.post("/{task_id}/enqueue", response_model=TaskAssignmentResponse)
async def enqueue_task(
    task_id: UUID,
    enqueue_request: TaskEnqueueRequest,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    current_tenant: Tenant = Depends(get_current_tenant)
):
    """
    Enqueue task for intelligent assignment to annotator.

    This endpoint:
    1. Validates task belongs to current tenant
    2. Calculates priority based on tier, SLA, and base priority
    3. Adds task to Redis priority queue
    4. Triggers background worker for assignment

    Returns immediate response with task queue status.
    Actual assignment happens asynchronously via Celery worker.
    """
    # Fetch task
    result = await db.execute(
        select(Task).where(Task.id == task_id)
    )
    task = result.scalar_one_or_none()

    if not task:
        raise ResourceNotFoundException("Task")

    # Enforce tenant isolation
    await enforce_tenant_isolation(current_tenant, task.tenant_id)

    # Validate task can be assigned
    if task.status not in ['pending', 'failed']:
        raise ValidationException(
            f"Task cannot be enqueued with status '{task.status}'. "
            "Only pending or failed tasks can be assigned."
        )

    # Initialize task router
    router = TaskRouter(db)

    try:
        # Enqueue task in priority queue
        success = await router.enqueue_task(task_id)

        if not success:
            raise ValidationException("Failed to enqueue task")

        # Get queue position
        queue_position = await redis_queue_manager.get_task_position(task_id)

        # Trigger background assignment worker
        background_tasks.add_task(
            assign_task_worker.delay,
            str(task_id)
        )

        logger.info(
            f"Task {task_id} enqueued with position {queue_position}"
        )

        return TaskAssignmentResponse(
            task_id=task_id,
            status="queued",
            priority=task.priority or 5,
            queue_position=queue_position,
            message="Task enqueued for assignment. Assignment will be processed shortly."
        )

    except Exception as e:
        logger.error(f"Failed to enqueue task {task_id}: {str(e)}")
        raise ValidationException(f"Failed to enqueue task: {str(e)}")


@router.post("/{task_id}/assign-now", response_model=TaskAssignmentResponse)
async def assign_task_immediately(
    task_id: UUID,
    enqueue_request: TaskEnqueueRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    current_tenant: Tenant = Depends(get_current_tenant)
):
    """
    Immediately assign task to best available annotator (synchronous).

    Use this endpoint for high-priority tasks that need immediate assignment.
    For normal tasks, use POST /tasks/{task_id}/enqueue instead.
    """
    # Fetch task
    result = await db.execute(
        select(Task).where(Task.id == task_id)
    )
    task = result.scalar_one_or_none()

    if not task:
        raise ResourceNotFoundException("Task")

    # Enforce tenant isolation
    await enforce_tenant_isolation(current_tenant, task.tenant_id)

    # Validate task can be assigned
    if task.status not in ['pending', 'failed']:
        raise ValidationException(
            f"Task cannot be assigned with status '{task.status}'"
        )

    # Initialize task router
    router = TaskRouter(db)

    try:
        # Attempt immediate assignment
        annotator = await router.assign_task_to_annotator(
            task_id=task_id,
            required_skills=enqueue_request.required_skills,
            clearance_level=enqueue_request.clearance_level
        )

        if annotator:
            logger.info(
                f"Task {task_id} immediately assigned to {annotator.email}"
            )

            return TaskAssignmentResponse(
                task_id=task_id,
                status="assigned",
                annotator=AnnotatorInfo(
                    id=annotator.id,
                    email=annotator.email,
                    first_name=annotator.first_name,
                    last_name=annotator.last_name,
                    rating=annotator.rating,
                    accuracy_score=annotator.accuracy_score,
                    tasks_completed=annotator.tasks_completed
                ),
                priority=task.priority or 5,
                message="Task successfully assigned to annotator"
            )
        else:
            # No annotator available - enqueue instead
            await router.enqueue_task(task_id)
            queue_position = await redis_queue_manager.get_task_position(task_id)

            logger.warning(
                f"No annotator available for task {task_id}. Enqueued instead."
            )

            return TaskAssignmentResponse(
                task_id=task_id,
                status="no_annotator",
                priority=task.priority or 5,
                queue_position=queue_position,
                message="No suitable annotator currently available. Task has been queued."
            )

    except Exception as e:
        logger.error(f"Failed to assign task {task_id}: {str(e)}")
        raise ValidationException(f"Failed to assign task: {str(e)}")
