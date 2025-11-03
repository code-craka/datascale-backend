"""
Failure Recovery API Endpoints

Provides endpoints for:
- Checking abandoned tasks
- Creating rework tasks for quality failures
- Viewing SLA breaches
- Manual task escalation
- Viewing dead letter queue
- Saving partial work
- Recovery metrics
"""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from typing import List, Optional
from uuid import UUID

from app.db.session import get_db
from app.core.tenant import get_current_tenant, enforce_tenant_isolation
from app.core.security import get_current_user
from app.models.tenant import Tenant
from app.models.user import User
from app.models.task import Task, TaskStatus
from app.services.failure_recovery import (
    FailureRecoveryService,
    get_failure_recovery_metrics
)
from app.schemas.failure_recovery import (
    AbandonmentCheckResponse,
    SLABreachCheckResponse,
    ReworkTaskCreate,
    ReworkTaskResponse,
    PartialSaveRequest,
    PartialSaveResponse,
    TaskEscalateRequest,
    TaskEscalateResponse,
    CleanupResponse,
    RecoveryMetricsResponse,
    DeadLetterTaskResponse,
    DeadLetterTaskUpdate,
    DeadLetterFilters,
    TaskDraftResponse
)
from sqlalchemy import select

router = APIRouter(prefix="/tasks/recovery", tags=["Failure Recovery"])


@router.post("/check-abandoned", response_model=AbandonmentCheckResponse)
async def check_abandoned_tasks(
    abandonment_threshold_hours: int = 24,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    current_tenant: Tenant = Depends(get_current_tenant)
):
    """
    Check for abandoned tasks and attempt reassignment.

    Requires admin privileges.

    **Args:**
    - abandonment_threshold_hours: Hours without update to consider abandoned (default: 24)

    **Returns:**
    - Number of tasks found, reassigned, and failed reassignments
    """
    # Check admin permission
    if current_user.role not in ['admin', 'project_manager']:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only admins and project managers can check abandoned tasks"
        )

    recovery_service = FailureRecoveryService(db)
    result = await recovery_service.handle_task_abandonment(
        abandonment_threshold_hours=abandonment_threshold_hours
    )

    return AbandonmentCheckResponse(**result)


@router.post("/rework/{task_id}", response_model=ReworkTaskResponse)
async def create_rework_task(
    task_id: UUID,
    request: ReworkTaskCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    current_tenant: Tenant = Depends(get_current_tenant)
):
    """
    Create a rework task for a failed quality check.

    **Args:**
    - task_id: Original task ID that failed QA
    - failure_reason: Reason for quality failure
    - qa_details: Details from QA pipeline

    **Returns:**
    - Rework task information or max attempts exceeded message
    """
    # Get task and verify tenant isolation
    result = await db.execute(select(Task).where(Task.id == task_id))
    task = result.scalar_one_or_none()

    if not task:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Task not found"
        )

    await enforce_tenant_isolation(current_tenant, task.tenant_id)

    # Check permission
    if current_user.role not in ['admin', 'project_manager', 'qa_reviewer']:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only admins, project managers, and QA reviewers can create rework tasks"
        )

    recovery_service = FailureRecoveryService(db)
    rework_task = await recovery_service.handle_quality_failure(
        task_id=task_id,
        failure_reason=request.failure_reason,
        qa_details=request.qa_details
    )

    if rework_task:
        return ReworkTaskResponse(
            rework_task_id=rework_task.id,
            original_task_id=task_id,
            status="rework_created",
            message="Rework task created and assigned to new annotator",
            rework_count=rework_task.attempts
        )
    else:
        return ReworkTaskResponse(
            rework_task_id=None,
            original_task_id=task_id,
            status="max_attempts_exceeded",
            message="Maximum rework attempts exceeded. Task moved to dead letter queue for manual review.",
            rework_count=task.max_attempts
        )


@router.get("/sla-breaches", response_model=SLABreachCheckResponse)
async def get_sla_breaches(
    warning_hours_before: int = 24,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    current_tenant: Tenant = Depends(get_current_tenant)
):
    """
    Get list of tasks at risk of or already breaching SLA.

    **Args:**
    - warning_hours_before: Hours before deadline to include in results (default: 24)

    **Returns:**
    - Count of breached, warned, and escalated tasks
    """
    recovery_service = FailureRecoveryService(db)
    result = await recovery_service.handle_sla_breach(
        warning_hours_before=warning_hours_before
    )

    return SLABreachCheckResponse(**result)


@router.post("/escalate/{task_id}", response_model=TaskEscalateResponse)
async def escalate_task(
    task_id: UUID,
    request: TaskEscalateRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    current_tenant: Tenant = Depends(get_current_tenant)
):
    """
    Manually escalate a task by increasing its priority.

    **Args:**
    - task_id: Task to escalate
    - priority: New priority (1-10, default: 10)
    - reason: Reason for escalation

    **Returns:**
    - Task escalation confirmation
    """
    # Get task and verify tenant isolation
    result = await db.execute(select(Task).where(Task.id == task_id))
    task = result.scalar_one_or_none()

    if not task:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Task not found"
        )

    await enforce_tenant_isolation(current_tenant, task.tenant_id)

    # Check permission
    if current_user.role not in ['admin', 'project_manager']:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only admins and project managers can escalate tasks"
        )

    old_priority = task.priority
    task.priority = request.priority
    await db.commit()

    # Log escalation
    from app.services.audit_logger import AuditLogger
    audit_logger = AuditLogger(db)
    await audit_logger.log_action(
        action="task_escalated",
        user_id=current_user.id,
        tenant_id=current_tenant.id,
        resource_type="task",
        resource_id=task_id,
        details={
            "old_priority": old_priority,
            "new_priority": request.priority,
            "reason": request.reason
        }
    )

    return TaskEscalateResponse(
        task_id=task_id,
        old_priority=old_priority,
        new_priority=request.priority,
        escalated=True,
        message=f"Task escalated from priority {old_priority} to {request.priority}"
    )


@router.get("/dead-letter", response_model=List[DeadLetterTaskResponse])
async def get_dead_letter_queue(
    tenant_id: Optional[UUID] = None,
    status: Optional[str] = None,
    limit: int = 100,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    current_tenant: Tenant = Depends(get_current_tenant)
):
    """
    View tasks in the dead letter queue (requires manual review).

    **Args:**
    - tenant_id: Filter by tenant (optional, admins only)
    - status: Filter by status (optional)
    - limit: Maximum number of tasks to return (default: 100)

    **Returns:**
    - List of dead letter tasks
    """
    # Non-admins can only see their tenant's tasks
    if current_user.role != 'admin':
        tenant_id = current_tenant.id

    recovery_service = FailureRecoveryService(db)

    from app.models.dead_letter_task import DeadLetterStatus
    status_enum = DeadLetterStatus(status) if status else None

    dead_letter_tasks = await recovery_service.get_dead_letter_tasks(
        tenant_id=tenant_id,
        status=status_enum,
        limit=limit
    )

    return [DeadLetterTaskResponse.from_orm(task) for task in dead_letter_tasks]


@router.post("/partial-save/{task_id}", response_model=PartialSaveResponse)
async def save_partial_annotation(
    task_id: UUID,
    user_id: Optional[UUID] = None,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    current_tenant: Tenant = Depends(get_current_tenant)
):
    """
    Save partial/draft work for a task.

    **Args:**
    - task_id: Task to save draft for
    - user_id: User who created the draft (optional, defaults to current user)

    **Returns:**
    - Draft save confirmation
    """
    # Get task and verify tenant isolation
    result = await db.execute(select(Task).where(Task.id == task_id))
    task = result.scalar_one_or_none()

    if not task:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Task not found"
        )

    await enforce_tenant_isolation(current_tenant, task.tenant_id)

    # Use current user if not specified
    if not user_id:
        user_id = current_user.id

    # Only allow saving own drafts unless admin
    if user_id != current_user.id and current_user.role not in ['admin', 'project_manager']:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Can only save own drafts"
        )

    recovery_service = FailureRecoveryService(db)
    saved = await recovery_service.recover_partial_annotations(
        task_id=task_id,
        user_id=user_id
    )

    if saved:
        # Get the draft
        draft = await recovery_service.get_task_draft(task_id)
        return PartialSaveResponse(
            saved=True,
            draft_id=draft.id if draft else None,
            task_id=task_id,
            message="Partial work saved successfully"
        )
    else:
        return PartialSaveResponse(
            saved=False,
            draft_id=None,
            task_id=task_id,
            message="No partial work found to save"
        )


@router.get("/drafts/{task_id}", response_model=Optional[TaskDraftResponse])
async def get_task_draft(
    task_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    current_tenant: Tenant = Depends(get_current_tenant)
):
    """
    Get the most recent draft for a task.

    **Args:**
    - task_id: Task to get draft for

    **Returns:**
    - Task draft or None if not found
    """
    # Get task and verify tenant isolation
    result = await db.execute(select(Task).where(Task.id == task_id))
    task = result.scalar_one_or_none()

    if not task:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Task not found"
        )

    await enforce_tenant_isolation(current_tenant, task.tenant_id)

    recovery_service = FailureRecoveryService(db)
    draft = await recovery_service.get_task_draft(task_id)

    if draft:
        return TaskDraftResponse.from_orm(draft)
    return None


@router.get("/metrics", response_model=RecoveryMetricsResponse)
async def get_recovery_metrics(
    tenant_id: Optional[UUID] = None,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    current_tenant: Tenant = Depends(get_current_tenant)
):
    """
    Get failure recovery metrics for the platform or a specific tenant.

    **Args:**
    - tenant_id: Filter by tenant (optional, admins only)

    **Returns:**
    - Key recovery metrics (abandonment rate, rework rate, SLA breach rate, etc.)
    """
    # Non-admins can only see their tenant's metrics
    if current_user.role != 'admin':
        tenant_id = current_tenant.id

    metrics = await get_failure_recovery_metrics(db, tenant_id)
    return RecoveryMetricsResponse(**metrics)


@router.post("/cleanup", response_model=CleanupResponse)
async def cleanup_stale_data(
    days_threshold: int = 30,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    Archive old dead letter tasks and cleanup stale data.

    Requires admin privileges.

    **Args:**
    - days_threshold: Days of inactivity before archiving (default: 30)

    **Returns:**
    - Cleanup results
    """
    # Check admin permission
    if current_user.role != 'admin':
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only admins can run cleanup operations"
        )

    recovery_service = FailureRecoveryService(db)
    result = await recovery_service.cleanup_stale_data(days_threshold=days_threshold)

    return CleanupResponse(
        archived_dead_letter_tasks=result['archived_dead_letter_tasks'],
        cutoff_days=result['cutoff_days'],
        message=f"Archived {result['archived_dead_letter_tasks']} dead letter tasks older than {days_threshold} days"
    )
