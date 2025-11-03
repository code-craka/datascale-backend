"""
Intelligent Task Routing Service

Handles priority-based task assignment to annotators with skill matching,
NDA clearance verification, and tenant isolation.
"""

import logging
from typing import Optional, List, Dict, Any
from datetime import datetime, timedelta
from uuid import UUID
from sqlalchemy import select, and_, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.task import Task, TaskStatus
from app.models.user import User, UserRole, UserStatus
from app.models.tenant import Tenant, TierEnum
from app.models.project import Project
from app.models.task_queue import TaskQueue
from app.services.redis_queue import redis_queue_manager
from app.core.exceptions import (
    ResourceNotFoundException,
    ValidationException,
    TenantIsolationException
)

logger = logging.getLogger(__name__)


class TaskRouter:
    """
    Intelligent task routing engine that assigns tasks to annotators
    based on skills, priority, SLA requirements, and tenant tier.
    """

    # Tier-based priority weights
    TIER_WEIGHTS = {
        TierEnum.enterprise: 10,
        TierEnum.startup: 5,
        TierEnum.academic: 1
    }

    def __init__(self, db: AsyncSession):
        self.db = db

    async def calculate_task_priority(
        self,
        task: Task,
        tenant: Tenant,
        project: Project
    ) -> int:
        """
        Calculate task priority score based on:
        - Base priority (1-10 from client)
        - Tenant tier weight
        - SLA urgency

        Args:
            task: Task object
            tenant: Tenant object
            project: Project object

        Returns:
            int: Calculated priority score (higher = more urgent)
        """
        # Base priority from task
        base_priority = task.priority or 5

        # Tier weight
        tier_weight = self.TIER_WEIGHTS.get(tenant.tier, 0)

        # SLA urgency calculation
        sla_urgency = 0
        if task.deadline:
            time_until_deadline = task.deadline - datetime.utcnow()
            hours_remaining = time_until_deadline.total_seconds() / 3600

            if hours_remaining < 24:
                sla_urgency = 20
            elif hours_remaining < 72:
                sla_urgency = 10
        elif project.sla_deadline:
            # Fall back to project SLA if task has no specific deadline
            time_until_deadline = project.sla_deadline - datetime.utcnow()
            hours_remaining = time_until_deadline.total_seconds() / 3600

            if hours_remaining < 24:
                sla_urgency = 20
            elif hours_remaining < 72:
                sla_urgency = 10

        calculated_priority = base_priority + tier_weight + sla_urgency

        logger.info(
            f"Task {task.id} priority: base={base_priority}, "
            f"tier={tier_weight}, sla={sla_urgency}, "
            f"total={calculated_priority}"
        )

        return calculated_priority

    async def find_available_annotators(
        self,
        required_skills: List[str],
        clearance_level: Optional[str] = None,
        tenant_id: Optional[UUID] = None,
        min_accuracy: float = 0.80,
        limit: int = 10
    ) -> List[User]:
        """
        Find available annotators matching requirements.

        Args:
            required_skills: List of required skill tags
            clearance_level: Minimum NDA clearance level (if required)
            tenant_id: Tenant ID for filtering (optional)
            min_accuracy: Minimum accuracy score (0-1)
            limit: Maximum annotators to return

        Returns:
            List of User objects ranked by rating and accuracy
        """
        query = select(User).where(
            and_(
                User.role.in_([UserRole.annotator, UserRole.reviewer]),
                User.status == UserStatus.active,
                User.accuracy_score >= min_accuracy
            )
        )

        # Skill matching: check if user's skills contain all required skills
        # Using PostgreSQL JSONB contains operator
        if required_skills:
            for skill in required_skills:
                query = query.where(
                    func.jsonb_path_exists(
                        User.skills,
                        f'$[*] ? (@ == "{skill}")'
                    )
                )

        # Clearance level check
        if clearance_level:
            query = query.where(User.clearance_level == clearance_level)

        # Optional tenant filtering (for tenant-specific annotator pools)
        if tenant_id:
            query = query.where(User.tenant_id == tenant_id)

        # Order by rating and accuracy (best first)
        query = query.order_by(
            User.rating.desc(),
            User.accuracy_score.desc()
        ).limit(limit)

        result = await self.db.execute(query)
        annotators = result.scalars().all()

        logger.info(
            f"Found {len(annotators)} annotators for skills {required_skills}"
        )

        return list(annotators)

    async def get_annotator_current_workload(self, user_id: UUID) -> int:
        """
        Get current number of active tasks assigned to annotator.

        Args:
            user_id: Annotator user ID

        Returns:
            int: Number of active tasks
        """
        # Check Redis cache first
        cached_workload = await redis_queue_manager.get_annotator_workload(user_id)

        # Verify with database
        query = select(func.count(Task.id)).where(
            and_(
                Task.assigned_to == user_id,
                Task.status.in_([TaskStatus.assigned, TaskStatus.in_progress])
            )
        )

        result = await self.db.execute(query)
        db_workload = result.scalar() or 0

        # Use the higher count to be safe
        workload = max(cached_workload, db_workload)

        logger.debug(f"Annotator {user_id} workload: {workload} tasks")

        return workload

    async def assign_task_to_annotator(
        self,
        task_id: UUID,
        required_skills: Optional[List[str]] = None,
        clearance_level: Optional[str] = None,
        max_workload: int = 5
    ) -> Optional[User]:
        """
        Assign task to the best available annotator.

        Args:
            task_id: Task UUID
            required_skills: Required skills (optional, can extract from task)
            clearance_level: Required NDA clearance
            max_workload: Maximum concurrent tasks per annotator

        Returns:
            Assigned User object or None if no suitable annotator found

        Raises:
            ResourceNotFoundException: If task not found
            TenantIsolationException: If tenant mismatch
        """
        # Fetch task with related data
        query = select(Task).where(Task.id == task_id)
        result = await self.db.execute(query)
        task = result.scalar_one_or_none()

        if not task:
            raise ResourceNotFoundException("Task")

        # Fetch project for SLA and requirements
        project_query = select(Project).where(Project.id == task.project_id)
        project_result = await self.db.execute(project_query)
        project = project_result.scalar_one_or_none()

        if not project:
            raise ResourceNotFoundException("Project")

        # Fetch tenant for tier-based priority
        tenant_query = select(Tenant).where(Tenant.id == task.tenant_id)
        tenant_result = await self.db.execute(tenant_query)
        tenant = tenant_result.scalar_one_or_none()

        if not tenant:
            raise ResourceNotFoundException("Tenant")

        # Ensure task belongs to same tenant as project
        if task.tenant_id != project.tenant_id:
            raise TenantIsolationException(
                f"Task {task_id} does not belong to project's tenant"
            )

        # Extract required skills from task data if not provided
        if not required_skills:
            task_data = task.task_data or {}
            required_skills = task_data.get("required_skills", [])

        # Find available annotators
        available_annotators = await self.find_available_annotators(
            required_skills=required_skills,
            clearance_level=clearance_level,
            min_accuracy=project.accuracy_requirement / 100.0 if project.accuracy_requirement else 0.80
        )

        if not available_annotators:
            logger.warning(
                f"No available annotators found for task {task_id} "
                f"with skills {required_skills}"
            )
            return None

        # Find annotator with lowest workload
        best_annotator = None
        lowest_workload = float('inf')

        for annotator in available_annotators:
            workload = await self.get_annotator_current_workload(annotator.id)

            if workload < max_workload and workload < lowest_workload:
                best_annotator = annotator
                lowest_workload = workload

        if not best_annotator:
            logger.warning(
                f"All annotators at capacity for task {task_id}"
            )
            return None

        # Assign task
        task.assigned_to = best_annotator.id
        task.assigned_at = datetime.utcnow()
        task.status = TaskStatus.assigned

        await self.db.commit()
        await self.db.refresh(task)

        # Update Redis workload counter
        await redis_queue_manager.increment_annotator_workload(best_annotator.id)

        # Remove from Redis queue if present
        await redis_queue_manager.remove_task(task_id)

        logger.info(
            f"Assigned task {task_id} to annotator {best_annotator.id} "
            f"({best_annotator.email})"
        )

        return best_annotator

    async def enqueue_task(self, task_id: UUID) -> bool:
        """
        Add task to priority queue for assignment.

        Args:
            task_id: Task UUID

        Returns:
            bool: True if successfully enqueued

        Raises:
            ResourceNotFoundException: If task not found
        """
        # Fetch task with relationships
        query = select(Task).where(Task.id == task_id)
        result = await self.db.execute(query)
        task = result.scalar_one_or_none()

        if not task:
            raise ResourceNotFoundException("Task")

        # Fetch project and tenant
        project_query = select(Project).where(Project.id == task.project_id)
        project_result = await self.db.execute(project_query)
        project = project_result.scalar_one_or_none()

        tenant_query = select(Tenant).where(Tenant.id == task.tenant_id)
        tenant_result = await self.db.execute(tenant_query)
        tenant = tenant_result.scalar_one_or_none()

        if not project or not tenant:
            raise ResourceNotFoundException("Project or Tenant")

        # Calculate priority
        priority = await self.calculate_task_priority(task, tenant, project)

        # Create or update TaskQueue entry
        queue_query = select(TaskQueue).where(TaskQueue.task_id == task_id)
        queue_result = await self.db.execute(queue_query)
        queue_entry = queue_result.scalar_one_or_none()

        if queue_entry:
            # Update existing entry
            queue_entry.base_priority = task.priority or 5
            queue_entry.tenant_tier_weight = self.TIER_WEIGHTS.get(tenant.tier, 0)

            # Calculate SLA urgency
            sla_urgency = 0
            if task.deadline:
                hours_remaining = (task.deadline - datetime.utcnow()).total_seconds() / 3600
                if hours_remaining < 24:
                    sla_urgency = 20
                elif hours_remaining < 72:
                    sla_urgency = 10

            queue_entry.sla_urgency_score = sla_urgency
        else:
            # Create new entry
            sla_urgency = 0
            if task.deadline:
                hours_remaining = (task.deadline - datetime.utcnow()).total_seconds() / 3600
                if hours_remaining < 24:
                    sla_urgency = 20
                elif hours_remaining < 72:
                    sla_urgency = 10

            queue_entry = TaskQueue(
                task_id=task_id,
                base_priority=task.priority or 5,
                tenant_tier_weight=self.TIER_WEIGHTS.get(tenant.tier, 0),
                sla_urgency_score=sla_urgency,
                queue_status="queued"
            )
            self.db.add(queue_entry)

        await self.db.commit()

        # Add to Redis queue
        metadata = {
            "task_type": task.task_type,
            "tenant_id": str(task.tenant_id),
            "project_id": str(task.project_id),
            "created_at": task.created_at.isoformat() if task.created_at else None
        }

        success = await redis_queue_manager.enqueue_task(
            task_id=task_id,
            priority=priority,
            metadata=metadata
        )

        if success:
            logger.info(
                f"Task {task_id} enqueued with priority {priority}"
            )

        return success

    async def process_queue_batch(self, batch_size: int = 10) -> Dict[str, Any]:
        """
        Process a batch of tasks from the queue.

        Args:
            batch_size: Number of tasks to process

        Returns:
            Dict with processing statistics
        """
        stats = {
            "processed": 0,
            "assigned": 0,
            "failed": 0,
            "no_annotator": 0
        }

        # Get next tasks from queue
        task_ids = await redis_queue_manager.get_next_tasks(limit=batch_size)

        for task_id_str in task_ids:
            stats["processed"] += 1

            try:
                task_id = UUID(task_id_str)

                # Attempt assignment
                annotator = await self.assign_task_to_annotator(task_id)

                if annotator:
                    stats["assigned"] += 1
                else:
                    stats["no_annotator"] += 1

            except Exception as e:
                logger.error(f"Failed to process task {task_id_str}: {str(e)}")
                stats["failed"] += 1

        logger.info(
            f"Queue batch processed: {stats['assigned']}/{stats['processed']} assigned"
        )

        return stats
