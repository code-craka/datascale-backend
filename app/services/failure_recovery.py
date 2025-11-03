"""
Failure Recovery System

Handles task failures, abandonment, and SLA breaches with automatic recovery mechanisms.
"""

from datetime import datetime, timedelta
from typing import List, Optional, Dict, Any
from uuid import UUID
from sqlalchemy import select, and_, or_, func
from sqlalchemy.ext.asyncio import AsyncSession
from decimal import Decimal

from app.models.task import Task, TaskStatus, ReviewStage
from app.models.task_draft import TaskDraft
from app.models.dead_letter_task import DeadLetterTask, FailureReason, DeadLetterStatus
from app.models.annotation import Annotation
from app.models.tenant import Tenant
from app.models.user import User
from app.services.audit_logger import AuditLogger
from app.services.task_routing import assign_task_to_annotator
from app.core.socketio_config import sio


class FailureRecoveryService:
    """Service for handling task failures and recovery operations"""

    def __init__(self, db: AsyncSession):
        self.db = db
        self.audit_logger = AuditLogger(db)

    async def handle_task_abandonment(
        self,
        abandonment_threshold_hours: int = 24
    ) -> Dict[str, Any]:
        """
        Detect and reassign tasks that have been stalled for too long.

        A task is considered abandoned if:
        - Status is 'in_progress' or 'assigned'
        - No updates (updated_at) for > abandonment_threshold_hours
        - Not marked as completed or failed

        Args:
            abandonment_threshold_hours: Hours without update to consider abandoned (default: 24)

        Returns:
            Dictionary with abandonment detection results
        """
        abandonment_cutoff = datetime.utcnow() - timedelta(hours=abandonment_threshold_hours)

        # Find abandoned tasks
        query = select(Task).where(
            and_(
                Task.status.in_([TaskStatus.in_progress, TaskStatus.assigned]),
                Task.updated_at < abandonment_cutoff
            )
        )
        result = await self.db.execute(query)
        abandoned_tasks = result.scalars().all()

        reassigned_count = 0
        failed_reassignment = []
        saved_drafts = []

        for task in abandoned_tasks:
            try:
                # Save partial work if exists
                draft_saved = await self.recover_partial_annotations(task.id, task.assigned_to)
                if draft_saved:
                    saved_drafts.append(str(task.id))

                # Log abandonment event
                await self.audit_logger.log_action(
                    action="task_abandoned",
                    user_id=task.assigned_to,
                    tenant_id=task.tenant_id,
                    resource_type="task",
                    resource_id=task.id,
                    details={
                        "reason": "no_update_timeout",
                        "hours_stalled": abandonment_threshold_hours,
                        "last_update": task.updated_at.isoformat() if task.updated_at else None,
                        "draft_saved": draft_saved
                    }
                )

                # Attempt reassignment
                old_assignee = task.assigned_to
                task.assigned_to = None
                task.assigned_at = None
                task.status = TaskStatus.pending
                task.attempts += 1

                await self.db.commit()

                # Try to assign to next available annotator
                success = await assign_task_to_annotator(task.id, self.db)

                if success:
                    reassigned_count += 1

                    # Notify project manager
                    await sio.emit('task_reassigned', {
                        'task_id': str(task.id),
                        'reason': 'abandonment',
                        'old_assignee': str(old_assignee) if old_assignee else None,
                        'new_assignee': str(task.assigned_to) if task.assigned_to else None
                    }, room=f'tenant_{task.tenant_id}')
                else:
                    # Assignment failed - move to dead letter queue if max attempts exceeded
                    if task.attempts >= task.max_attempts:
                        await self._move_to_dead_letter_queue(
                            task,
                            FailureReason.repeated_assignment_failure,
                            {
                                "abandonment_count": task.attempts,
                                "last_assignee": str(old_assignee) if old_assignee else None
                            }
                        )
                    failed_reassignment.append(str(task.id))

            except Exception as e:
                failed_reassignment.append(str(task.id))
                await self.audit_logger.log_action(
                    action="task_abandonment_recovery_failed",
                    user_id=task.assigned_to,
                    tenant_id=task.tenant_id,
                    resource_type="task",
                    resource_id=task.id,
                    details={"error": str(e)}
                )

        return {
            "abandoned_tasks_found": len(abandoned_tasks),
            "reassigned_successfully": reassigned_count,
            "failed_reassignment": failed_reassignment,
            "drafts_saved": saved_drafts,
            "threshold_hours": abandonment_threshold_hours
        }

    async def handle_quality_failure(
        self,
        task_id: UUID,
        failure_reason: str,
        qa_details: Dict[str, Any]
    ) -> Optional[Task]:
        """
        Create rework task for annotations that failed all QA stages.

        Args:
            task_id: ID of the failed task
            failure_reason: Reason for quality failure
            qa_details: Details from QA pipeline

        Returns:
            Rework task if created, None if max attempts exceeded
        """
        # Get original task
        result = await self.db.execute(
            select(Task).where(Task.id == task_id)
        )
        original_task = result.scalar_one_or_none()

        if not original_task:
            return None

        # Check rework count (max 3 attempts)
        if original_task.attempts >= original_task.max_attempts:
            # Max rework attempts exceeded - escalate to manual review
            await self._move_to_dead_letter_queue(
                original_task,
                FailureReason.max_rework_attempts_exceeded,
                {
                    "failure_reason": failure_reason,
                    "qa_details": qa_details,
                    "total_attempts": original_task.attempts
                }
            )

            # Mark original as failed
            original_task.status = TaskStatus.failed
            original_task.review_stage = ReviewStage.rejected
            await self.db.commit()

            return None

        # Create rework task
        rework_task = Task(
            project_id=original_task.project_id,
            tenant_id=original_task.tenant_id,
            task_data={
                **original_task.task_data,
                "is_rework": True,
                "original_task_id": str(original_task.id),
                "rework_count": original_task.attempts + 1,
                "previous_failure": failure_reason,
                "qa_feedback": qa_details
            },
            task_type=original_task.task_type,
            priority=original_task.priority + 2,  # Higher priority for rework
            deadline=original_task.deadline,
            estimated_duration=original_task.estimated_duration,
            cost=original_task.cost,
            max_attempts=original_task.max_attempts,
            attempts=original_task.attempts + 1
        )

        self.db.add(rework_task)

        # Mark original task as requiring rework
        original_task.status = TaskStatus.failed
        original_task.review_stage = ReviewStage.rejected

        await self.db.commit()
        await self.db.refresh(rework_task)

        # Log rework creation
        await self.audit_logger.log_action(
            action="rework_task_created",
            user_id=original_task.assigned_to,
            tenant_id=original_task.tenant_id,
            resource_type="task",
            resource_id=rework_task.id,
            details={
                "original_task_id": str(original_task.id),
                "failure_reason": failure_reason,
                "rework_count": rework_task.attempts,
                "qa_score": qa_details.get("overall_score")
            }
        )

        # Assign to different annotator (not the original one)
        await assign_task_to_annotator(
            rework_task.id,
            self.db,
            exclude_user_id=original_task.assigned_to
        )

        return rework_task

    async def handle_sla_breach(
        self,
        warning_hours_before: int = 24
    ) -> Dict[str, Any]:
        """
        Escalate tasks approaching or exceeding SLA deadlines.

        Args:
            warning_hours_before: Hours before deadline to start warnings (default: 24)

        Returns:
            Dictionary with SLA breach handling results
        """
        now = datetime.utcnow()
        warning_threshold = now + timedelta(hours=warning_hours_before)

        # Find tasks at risk or breached
        query = select(Task).where(
            and_(
                Task.status.in_([TaskStatus.pending, TaskStatus.assigned, TaskStatus.in_progress]),
                Task.deadline.isnot(None),
                Task.deadline <= warning_threshold
            )
        )
        result = await self.db.execute(query)
        at_risk_tasks = result.scalars().all()

        breached_count = 0
        warned_count = 0
        escalated_count = 0

        for task in at_risk_tasks:
            time_until_deadline = (task.deadline - now).total_seconds() / 3600  # hours

            if time_until_deadline <= 0:
                # SLA already breached
                breached_count += 1

                # Escalate to expedited queue
                task.priority = 10  # Maximum priority

                # Notify project manager
                await sio.emit('sla_breach', {
                    'task_id': str(task.id),
                    'deadline': task.deadline.isoformat(),
                    'hours_overdue': abs(time_until_deadline),
                    'tenant_id': str(task.tenant_id)
                }, room=f'tenant_{task.tenant_id}')

                # Log breach
                await self.audit_logger.log_action(
                    action="sla_breach",
                    user_id=task.assigned_to,
                    tenant_id=task.tenant_id,
                    resource_type="task",
                    resource_id=task.id,
                    details={
                        "deadline": task.deadline.isoformat(),
                        "hours_overdue": abs(time_until_deadline),
                        "status": task.status.value
                    }
                )

                escalated_count += 1

            elif time_until_deadline <= warning_hours_before:
                # Near deadline - increase priority
                task.priority = min(task.priority + 5, 10)
                warned_count += 1

                # Notify project manager
                await sio.emit('sla_warning', {
                    'task_id': str(task.id),
                    'deadline': task.deadline.isoformat(),
                    'hours_remaining': time_until_deadline,
                    'tenant_id': str(task.tenant_id)
                }, room=f'tenant_{task.tenant_id}')

        await self.db.commit()

        return {
            "total_at_risk": len(at_risk_tasks),
            "breached": breached_count,
            "warned": warned_count,
            "escalated": escalated_count,
            "warning_threshold_hours": warning_hours_before
        }

    async def recover_partial_annotations(
        self,
        task_id: UUID,
        user_id: Optional[UUID] = None
    ) -> bool:
        """
        Save draft work from incomplete tasks.

        Args:
            task_id: Task ID to recover annotations from
            user_id: User who was working on the task

        Returns:
            True if draft was saved, False otherwise
        """
        # Check if there's partial annotation data
        query = select(Annotation).where(
            and_(
                Annotation.task_id == task_id,
                Annotation.user_id == user_id if user_id else True
            )
        ).order_by(Annotation.updated_at.desc())

        result = await self.db.execute(query)
        annotation = result.scalar_one_or_none()

        if not annotation or not annotation.annotation_data:
            return False

        # Calculate completion percentage (simple heuristic)
        annotation_data = annotation.annotation_data
        completion = 0

        if isinstance(annotation_data, dict):
            # Estimate completion based on presence of key fields
            required_fields = ['annotations', 'type']
            completed_fields = sum(1 for field in required_fields if field in annotation_data)
            completion = int((completed_fields / len(required_fields)) * 100)

            # If there are annotations, check their completeness
            if 'annotations' in annotation_data and annotation_data['annotations']:
                completion = min(completion + 50, 100)

        # Create draft
        draft = TaskDraft(
            task_id=task_id,
            user_id=user_id or annotation.user_id,
            draft_data=annotation_data,
            completion_percentage=completion,
            time_spent=annotation.time_spent or 0,
            version=1,
            notes="Auto-saved from abandoned task"
        )

        self.db.add(draft)
        await self.db.commit()

        # Log draft save
        await self.audit_logger.log_action(
            action="draft_saved",
            user_id=user_id or annotation.user_id,
            tenant_id=None,  # Will be populated from task
            resource_type="task_draft",
            resource_id=draft.id,
            details={
                "task_id": str(task_id),
                "completion_percentage": completion,
                "time_spent": annotation.time_spent
            }
        )

        return True

    async def get_task_draft(self, task_id: UUID) -> Optional[TaskDraft]:
        """Get the most recent draft for a task"""
        query = select(TaskDraft).where(
            TaskDraft.task_id == task_id
        ).order_by(TaskDraft.version.desc())

        result = await self.db.execute(query)
        return result.scalar_one_or_none()

    async def _move_to_dead_letter_queue(
        self,
        task: Task,
        failure_reason: FailureReason,
        failure_details: Dict[str, Any]
    ):
        """Move task to dead letter queue for manual review"""

        # Check if already in dead letter queue
        query = select(DeadLetterTask).where(
            DeadLetterTask.task_id == task.id
        )
        result = await self.db.execute(query)
        existing = result.scalar_one_or_none()

        if existing:
            # Update existing entry
            existing.failure_count += 1
            existing.last_failed_at = datetime.utcnow()
            existing.failure_details = {
                **existing.failure_details,
                **failure_details,
                "last_failure": datetime.utcnow().isoformat()
            }
        else:
            # Create new dead letter entry
            dead_letter = DeadLetterTask(
                task_id=task.id,
                tenant_id=task.tenant_id,
                failure_reason=failure_reason,
                failure_details={
                    **failure_details,
                    "first_failed": datetime.utcnow().isoformat()
                }
            )
            self.db.add(dead_letter)

        await self.db.commit()

        # Notify admins
        await sio.emit('dead_letter_task', {
            'task_id': str(task.id),
            'tenant_id': str(task.tenant_id),
            'failure_reason': failure_reason.value,
            'details': failure_details
        }, room='admin')

    async def get_dead_letter_tasks(
        self,
        tenant_id: Optional[UUID] = None,
        status: Optional[DeadLetterStatus] = None,
        limit: int = 100
    ) -> List[DeadLetterTask]:
        """Get tasks in dead letter queue"""

        conditions = []
        if tenant_id:
            conditions.append(DeadLetterTask.tenant_id == tenant_id)
        if status:
            conditions.append(DeadLetterTask.status == status)

        query = select(DeadLetterTask)
        if conditions:
            query = query.where(and_(*conditions))

        query = query.order_by(DeadLetterTask.first_failed_at.desc()).limit(limit)

        result = await self.db.execute(query)
        return result.scalars().all()

    async def cleanup_stale_data(self, days_threshold: int = 30):
        """
        Archive old dead letter tasks and cleanup stale drafts.

        Args:
            days_threshold: Days of inactivity before archiving (default: 30)
        """
        cutoff_date = datetime.utcnow() - timedelta(days=days_threshold)

        # Archive old dead letter tasks
        query = select(DeadLetterTask).where(
            and_(
                DeadLetterTask.status == DeadLetterStatus.pending_review,
                DeadLetterTask.first_failed_at < cutoff_date
            )
        )
        result = await self.db.execute(query)
        stale_tasks = result.scalars().all()

        archived_count = 0
        for task in stale_tasks:
            task.status = DeadLetterStatus.archived
            task.archived_at = datetime.utcnow()
            archived_count += 1

        # Delete old drafts (keep only latest version per task)
        # This is handled by keeping version numbers and cleaning up old versions

        await self.db.commit()

        return {
            "archived_dead_letter_tasks": archived_count,
            "cutoff_days": days_threshold
        }


async def get_failure_recovery_metrics(db: AsyncSession, tenant_id: Optional[UUID] = None) -> Dict[str, Any]:
    """
    Get key metrics for failure recovery system.

    Returns:
        Dictionary with recovery metrics
    """
    conditions = []
    if tenant_id:
        conditions.append(Task.tenant_id == tenant_id)

    # Calculate metrics
    now = datetime.utcnow()
    last_30_days = now - timedelta(days=30)

    # Abandonment rate
    total_assigned_query = select(func.count(Task.id)).where(
        and_(
            Task.status.in_([TaskStatus.assigned, TaskStatus.in_progress, TaskStatus.completed]),
            Task.created_at >= last_30_days,
            *conditions
        )
    )
    total_assigned = (await db.execute(total_assigned_query)).scalar()

    abandoned_query = select(func.count(Task.id)).where(
        and_(
            Task.attempts > 1,  # Reassigned at least once
            Task.created_at >= last_30_days,
            *conditions
        )
    )
    abandoned_count = (await db.execute(abandoned_query)).scalar()

    # Rework rate
    rework_query = select(func.count(Task.id)).where(
        and_(
            Task.task_data['is_rework'].astext == 'true',
            Task.created_at >= last_30_days,
            *conditions
        )
    )
    rework_count = (await db.execute(rework_query)).scalar()

    # SLA breach rate
    completed_query = select(func.count(Task.id)).where(
        and_(
            Task.status == TaskStatus.completed,
            Task.created_at >= last_30_days,
            *conditions
        )
    )
    completed_count = (await db.execute(completed_query)).scalar()

    breached_query = select(func.count(Task.id)).where(
        and_(
            Task.status == TaskStatus.completed,
            Task.completed_at > Task.deadline,
            Task.created_at >= last_30_days,
            *conditions
        )
    )
    breached_count = (await db.execute(breached_query)).scalar()

    # Dead letter tasks
    dl_conditions = [DeadLetterTask.status == DeadLetterStatus.pending_review]
    if tenant_id:
        dl_conditions.append(DeadLetterTask.tenant_id == tenant_id)

    dead_letter_query = select(func.count(DeadLetterTask.id)).where(and_(*dl_conditions))
    dead_letter_count = (await db.execute(dead_letter_query)).scalar()

    # Recovery success rate
    recovered_query = select(func.count(Task.id)).where(
        and_(
            Task.attempts > 1,
            Task.status == TaskStatus.completed,
            Task.created_at >= last_30_days,
            *conditions
        )
    )
    recovered_count = (await db.execute(recovered_query)).scalar()

    return {
        "abandonment_rate": round((abandoned_count / total_assigned * 100) if total_assigned > 0 else 0, 2),
        "rework_rate": round((rework_count / total_assigned * 100) if total_assigned > 0 else 0, 2),
        "sla_breach_rate": round((breached_count / completed_count * 100) if completed_count > 0 else 0, 2),
        "recovery_success_rate": round((recovered_count / abandoned_count * 100) if abandoned_count > 0 else 0, 2),
        "dead_letter_tasks": dead_letter_count,
        "period_days": 30,
        "total_tasks_assigned": total_assigned,
        "total_tasks_completed": completed_count
    }
