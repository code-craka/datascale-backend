"""
Workforce Management Service

Manages annotator capacity, availability, performance tracking,
and task redistribution for optimal workforce utilization.

Features:
- Real-time capacity calculation based on workload
- Skill and clearance-based filtering
- Performance analytics (accuracy, velocity, earnings)
- Automatic task redistribution on annotator churn
- Training recommendations based on error patterns
"""

import logging
from typing import Dict, Any, List, Optional, Tuple
from decimal import Decimal
from datetime import datetime, timedelta
from uuid import UUID
from sqlalchemy import select, func, and_, or_, desc, case
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.user import User, UserRole
from app.models.task import Task, TaskStatus
from app.models.annotation import Annotation
from app.models.quality_audit import QualityAudit, QAStatus
from app.services.redis_queue import redis_queue_manager
from app.services.task_routing import TaskRouter

logger = logging.getLogger(__name__)


class WorkforceManager:
    """
    Manages annotator workforce including capacity planning,
    performance tracking, and task redistribution.
    """

    # Capacity constants
    MAX_CONCURRENT_TASKS = 5
    OPTIMAL_CONCURRENT_TASKS = 3
    MIN_ACCURACY_THRESHOLD = 75.0
    INACTIVE_DAYS_THRESHOLD = 7
    TRAINING_NEEDED_ACCURACY = 85.0

    # Performance rating thresholds
    RATING_EXCELLENT = 95.0
    RATING_GOOD = 90.0
    RATING_AVERAGE = 85.0
    RATING_POOR = 80.0

    def __init__(self, db: AsyncSession):
        self.db = db

    async def find_available_annotators(
        self,
        required_skills: Optional[List[str]] = None,
        clearance_level: Optional[str] = None,
        min_accuracy: Optional[float] = None,
        limit: int = 100
    ) -> List[Dict[str, Any]]:
        """
        Find available annotators matching criteria.

        Args:
            required_skills: List of required skills
            clearance_level: Required clearance level
            min_accuracy: Minimum accuracy percentage
            limit: Maximum number of annotators to return

        Returns:
            List of annotator profiles with availability info
        """
        # Build base query for annotators
        query = select(User).where(
            User.role.in_([UserRole.annotator, UserRole.reviewer]),
            User.status == 'active'
        )

        # Filter by clearance level
        if clearance_level:
            query = query.where(User.clearance_level == clearance_level)

        # Filter by skills using JSONB path query
        if required_skills:
            for skill in required_skills:
                query = query.where(
                    func.jsonb_path_exists(
                        User.skills,
                        f'$[*] ? (@ == "{skill}")'
                    )
                )

        # Filter by accuracy if specified
        if min_accuracy:
            query = query.where(User.avg_accuracy >= min_accuracy)

        # Order by rating and availability
        query = query.order_by(desc(User.rating), desc(User.avg_accuracy))
        query = query.limit(limit)

        result = await self.db.execute(query)
        annotators = result.scalars().all()

        # Check capacity for each annotator
        available_annotators = []
        for annotator in annotators:
            capacity_info = await self.calculate_annotator_capacity(annotator.id)

            if capacity_info['available_capacity'] > 0:
                available_annotators.append({
                    'id': str(annotator.id),
                    'email': annotator.email,
                    'skills': annotator.skills or [],
                    'clearance_level': annotator.clearance_level,
                    'rating': float(annotator.rating or 0),
                    'avg_accuracy': float(annotator.avg_accuracy or 0),
                    'capacity': capacity_info,
                    'last_active': annotator.last_login.isoformat() if annotator.last_login else None
                })

        logger.info(
            f"Found {len(available_annotators)} available annotators "
            f"(skills={required_skills}, clearance={clearance_level})"
        )

        return available_annotators

    async def calculate_annotator_capacity(
        self,
        annotator_id: UUID
    ) -> Dict[str, Any]:
        """
        Calculate annotator's current capacity and workload.

        Args:
            annotator_id: Annotator user ID

        Returns:
            Dict with capacity metrics
        """
        # Get current workload from Redis
        workload = await redis_queue_manager.get_annotator_workload(annotator_id)

        # Get active tasks from database
        result = await self.db.execute(
            select(func.count(Task.id)).where(
                Task.assigned_to == annotator_id,
                Task.status.in_([TaskStatus.in_progress, TaskStatus.assigned])
            )
        )
        active_tasks = result.scalar() or 0

        # Calculate capacity
        available_capacity = max(0, self.MAX_CONCURRENT_TASKS - active_tasks)
        utilization_percent = (active_tasks / self.MAX_CONCURRENT_TASKS) * 100

        # Determine capacity status
        if active_tasks >= self.MAX_CONCURRENT_TASKS:
            capacity_status = 'full'
        elif active_tasks >= self.OPTIMAL_CONCURRENT_TASKS:
            capacity_status = 'optimal'
        else:
            capacity_status = 'available'

        return {
            'max_capacity': self.MAX_CONCURRENT_TASKS,
            'active_tasks': active_tasks,
            'available_capacity': available_capacity,
            'utilization_percent': round(utilization_percent, 2),
            'capacity_status': capacity_status,
            'redis_workload': workload  # May differ if Redis is out of sync
        }

    async def update_annotator_stats(
        self,
        annotator_id: UUID,
        period_days: int = 30
    ) -> Dict[str, Any]:
        """
        Update annotator statistics for performance tracking.

        Calculates:
        - Average accuracy (from quality audits)
        - Task completion rate
        - Average rating
        - Total earnings
        - Velocity (tasks per hour)

        Args:
            annotator_id: Annotator user ID
            period_days: Period to calculate stats (default 30 days)

        Returns:
            Updated statistics
        """
        since_date = datetime.utcnow() - timedelta(days=period_days)

        # Get annotator
        result = await self.db.execute(
            select(User).where(User.id == annotator_id)
        )
        annotator = result.scalar_one_or_none()
        if not annotator:
            raise ValueError(f"Annotator {annotator_id} not found")

        # Calculate accuracy from quality audits
        accuracy_result = await self.db.execute(
            select(func.avg(QualityAudit.overall_score)).where(
                QualityAudit.reviewer_id == annotator_id,
                QualityAudit.created_at >= since_date,
                QualityAudit.status == QAStatus.passed
            )
        )
        avg_accuracy = accuracy_result.scalar() or 0.0

        # Get task completion stats
        completed_result = await self.db.execute(
            select(func.count(Task.id)).where(
                Task.assigned_to == annotator_id,
                Task.status == TaskStatus.completed,
                Task.completed_at >= since_date
            )
        )
        completed_tasks = completed_result.scalar() or 0

        total_result = await self.db.execute(
            select(func.count(Task.id)).where(
                Task.assigned_to == annotator_id,
                Task.assigned_at >= since_date
            )
        )
        total_assigned = total_result.scalar() or 1  # Avoid division by zero

        completion_rate = (completed_tasks / total_assigned) * 100

        # Calculate velocity (tasks per hour)
        time_spent_result = await self.db.execute(
            select(func.sum(Annotation.time_spent)).where(
                Annotation.user_id == annotator_id,
                Annotation.created_at >= since_date
            )
        )
        total_time_seconds = time_spent_result.scalar() or 0
        total_time_hours = max(0.1, total_time_seconds / 3600)  # Avoid division by zero
        velocity = completed_tasks / total_time_hours

        # Calculate earnings (40% of task prices)
        # Note: In production, this would come from actual payment records
        earnings_result = await self.db.execute(
            select(func.sum(Task.estimated_price)).where(
                Task.assigned_to == annotator_id,
                Task.status == TaskStatus.completed,
                Task.completed_at >= since_date
            )
        )
        total_task_value = earnings_result.scalar() or Decimal('0')
        earnings = float(total_task_value * Decimal('0.40'))  # 40% to annotator

        # Calculate overall rating
        rating = self._calculate_rating(avg_accuracy, completion_rate, velocity)

        # Update user record
        annotator.avg_accuracy = avg_accuracy
        annotator.rating = rating
        annotator.total_tasks_completed = (annotator.total_tasks_completed or 0) + completed_tasks
        annotator.updated_at = datetime.utcnow()

        await self.db.commit()
        await self.db.refresh(annotator)

        stats = {
            'annotator_id': str(annotator_id),
            'period_days': period_days,
            'avg_accuracy': round(avg_accuracy, 2),
            'completion_rate': round(completion_rate, 2),
            'rating': round(rating, 2),
            'completed_tasks': completed_tasks,
            'total_assigned': total_assigned,
            'velocity': round(velocity, 2),  # tasks per hour
            'earnings': round(earnings, 2),
            'updated_at': datetime.utcnow().isoformat()
        }

        logger.info(
            f"Updated stats for annotator {annotator_id}: "
            f"accuracy={avg_accuracy:.1f}%, rating={rating:.1f}"
        )

        return stats

    def _calculate_rating(
        self,
        accuracy: float,
        completion_rate: float,
        velocity: float
    ) -> float:
        """
        Calculate overall annotator rating (0-100).

        Weights:
        - Accuracy: 50%
        - Completion rate: 30%
        - Velocity: 20%

        Args:
            accuracy: Average accuracy percentage
            completion_rate: Task completion rate
            velocity: Tasks per hour

        Returns:
            Overall rating (0-100)
        """
        # Normalize velocity (assume 1 task/hour is average, 3 tasks/hour is excellent)
        velocity_normalized = min(100, (velocity / 3.0) * 100)

        # Weighted average
        rating = (
            accuracy * 0.5 +
            completion_rate * 0.3 +
            velocity_normalized * 0.2
        )

        return min(100, max(0, rating))

    async def handle_annotator_churn(
        self,
        annotator_id: UUID,
        reason: str = 'inactive'
    ) -> Dict[str, Any]:
        """
        Handle annotator leaving or becoming inactive.

        Redistributes all assigned and in-progress tasks to other annotators.

        Args:
            annotator_id: Annotator user ID
            reason: Reason for churn ('inactive', 'quit', 'suspended')

        Returns:
            Dict with redistribution stats
        """
        # Get all active tasks assigned to this annotator
        result = await self.db.execute(
            select(Task).where(
                Task.assigned_to == annotator_id,
                Task.status.in_([TaskStatus.assigned, TaskStatus.in_progress])
            )
        )
        tasks_to_reassign = result.scalars().all()

        if not tasks_to_reassign:
            logger.info(f"No tasks to reassign for annotator {annotator_id}")
            return {
                'annotator_id': str(annotator_id),
                'reason': reason,
                'tasks_reassigned': 0
            }

        # Mark annotator as inactive
        annotator_result = await self.db.execute(
            select(User).where(User.id == annotator_id)
        )
        annotator = annotator_result.scalar_one_or_none()
        if annotator:
            annotator.status = 'inactive'
            annotator.updated_at = datetime.utcnow()

        # Unassign tasks and re-enqueue
        router = TaskRouter(self.db)
        reassigned_count = 0
        failed_count = 0

        for task in tasks_to_reassign:
            try:
                # Unassign task
                task.assigned_to = None
                task.status = TaskStatus.pending
                task.assigned_at = None

                # Clear workload in Redis
                await redis_queue_manager.decrement_annotator_workload(annotator_id)

                # Re-enqueue with original priority
                success = await router.enqueue_task(task.id)

                if success:
                    reassigned_count += 1
                    logger.info(f"Reassigned task {task.id} from churned annotator {annotator_id}")
                else:
                    failed_count += 1
                    logger.error(f"Failed to reassign task {task.id}")

            except Exception as e:
                failed_count += 1
                logger.error(f"Error reassigning task {task.id}: {str(e)}")

        await self.db.commit()

        result = {
            'annotator_id': str(annotator_id),
            'reason': reason,
            'tasks_reassigned': reassigned_count,
            'tasks_failed': failed_count,
            'total_tasks': len(tasks_to_reassign)
        }

        logger.warning(
            f"Handled annotator churn: {annotator_id} ({reason}) - "
            f"{reassigned_count} tasks reassigned"
        )

        return result

    async def recommend_training(
        self,
        annotator_id: UUID,
        min_sample_size: int = 10
    ) -> Dict[str, Any]:
        """
        Recommend training based on error patterns.

        Analyzes quality audits to identify:
        - Task types with low accuracy
        - Common error patterns
        - Skills needing improvement

        Args:
            annotator_id: Annotator user ID
            min_sample_size: Minimum audits needed for recommendation

        Returns:
            Training recommendations
        """
        # Get quality audits for this annotator
        result = await self.db.execute(
            select(QualityAudit, Task).join(
                Task, QualityAudit.task_id == Task.id
            ).where(
                QualityAudit.reviewer_id == annotator_id,
                QualityAudit.created_at >= datetime.utcnow() - timedelta(days=30)
            )
        )
        audits_and_tasks = result.all()

        if len(audits_and_tasks) < min_sample_size:
            return {
                'annotator_id': str(annotator_id),
                'training_needed': False,
                'reason': f'Insufficient data (need {min_sample_size} audits, have {len(audits_and_tasks)})'
            }

        # Analyze by task type
        task_type_performance: Dict[str, List[float]] = {}
        error_patterns: Dict[str, int] = {}

        for audit, task in audits_and_tasks:
            task_type = task.task_type
            if task_type not in task_type_performance:
                task_type_performance[task_type] = []

            task_type_performance[task_type].append(audit.overall_score)

            # Extract error patterns from audit details
            if audit.audit_details and isinstance(audit.audit_details, dict):
                issues = audit.audit_details.get('issues', [])
                for issue in issues:
                    issue_type = issue.get('type', 'unknown')
                    error_patterns[issue_type] = error_patterns.get(issue_type, 0) + 1

        # Identify weak areas
        weak_task_types = []
        for task_type, scores in task_type_performance.items():
            avg_score = sum(scores) / len(scores)
            if avg_score < self.TRAINING_NEEDED_ACCURACY and len(scores) >= 3:
                weak_task_types.append({
                    'task_type': task_type,
                    'avg_accuracy': round(avg_score, 2),
                    'sample_size': len(scores)
                })

        # Rank error patterns
        top_errors = sorted(
            error_patterns.items(),
            key=lambda x: x[1],
            reverse=True
        )[:5]

        training_needed = len(weak_task_types) > 0 or len(top_errors) > 0

        recommendations = {
            'annotator_id': str(annotator_id),
            'training_needed': training_needed,
            'total_audits': len(audits_and_tasks),
            'weak_task_types': weak_task_types,
            'common_errors': [
                {'error_type': error_type, 'frequency': count}
                for error_type, count in top_errors
            ],
            'recommended_actions': []
        }

        # Generate specific recommendations
        if weak_task_types:
            for weak in weak_task_types:
                recommendations['recommended_actions'].append(
                    f"Complete training module for {weak['task_type']} "
                    f"(current accuracy: {weak['avg_accuracy']}%)"
                )

        if top_errors:
            top_error_type = top_errors[0][0]
            recommendations['recommended_actions'].append(
                f"Review best practices for avoiding '{top_error_type}' errors"
            )

        # Overall accuracy check
        result = await self.db.execute(
            select(User).where(User.id == annotator_id)
        )
        annotator = result.scalar_one_or_none()

        if annotator and annotator.avg_accuracy < self.TRAINING_NEEDED_ACCURACY:
            recommendations['recommended_actions'].append(
                f"General quality improvement training "
                f"(overall accuracy: {annotator.avg_accuracy:.1f}%)"
            )

        logger.info(
            f"Training recommendations for {annotator_id}: "
            f"needed={training_needed}, weak_areas={len(weak_task_types)}"
        )

        return recommendations

    async def detect_inactive_annotators(
        self,
        inactive_days: int = 7
    ) -> List[Dict[str, Any]]:
        """
        Detect annotators who have been inactive for a period.

        Args:
            inactive_days: Days of inactivity threshold

        Returns:
            List of inactive annotator IDs and info
        """
        inactive_threshold = datetime.utcnow() - timedelta(days=inactive_days)

        result = await self.db.execute(
            select(User).where(
                User.role.in_([UserRole.annotator, UserRole.reviewer]),
                User.status == 'active',
                or_(
                    User.last_login < inactive_threshold,
                    User.last_login.is_(None)
                )
            )
        )
        inactive_annotators = result.scalars().all()

        inactive_list = []
        for annotator in inactive_annotators:
            # Check if they have active tasks
            task_result = await self.db.execute(
                select(func.count(Task.id)).where(
                    Task.assigned_to == annotator.id,
                    Task.status.in_([TaskStatus.assigned, TaskStatus.in_progress])
                )
            )
            active_task_count = task_result.scalar() or 0

            inactive_list.append({
                'annotator_id': str(annotator.id),
                'email': annotator.email,
                'last_login': annotator.last_login.isoformat() if annotator.last_login else None,
                'days_inactive': (datetime.utcnow() - annotator.last_login).days if annotator.last_login else None,
                'active_tasks': active_task_count,
                'should_reassign': active_task_count > 0
            })

        logger.info(f"Detected {len(inactive_list)} inactive annotators ({inactive_days}+ days)")

        return inactive_list

    async def get_workforce_overview(self) -> Dict[str, Any]:
        """
        Get high-level workforce statistics.

        Returns:
            Dict with workforce metrics
        """
        # Total annotators by status
        total_result = await self.db.execute(
            select(
                func.count(User.id).label('total'),
                User.status
            ).where(
                User.role.in_([UserRole.annotator, UserRole.reviewer])
            ).group_by(User.status)
        )
        status_counts = {row.status: row.total for row in total_result}

        # Capacity utilization
        active_annotators = status_counts.get('active', 0)
        total_capacity = active_annotators * self.MAX_CONCURRENT_TASKS

        active_tasks_result = await self.db.execute(
            select(func.count(Task.id)).where(
                Task.status.in_([TaskStatus.assigned, TaskStatus.in_progress])
            )
        )
        active_tasks = active_tasks_result.scalar() or 0

        utilization = (active_tasks / total_capacity * 100) if total_capacity > 0 else 0

        # Average performance
        avg_accuracy_result = await self.db.execute(
            select(func.avg(User.avg_accuracy)).where(
                User.role.in_([UserRole.annotator, UserRole.reviewer]),
                User.status == 'active'
            )
        )
        avg_accuracy = avg_accuracy_result.scalar() or 0

        avg_rating_result = await self.db.execute(
            select(func.avg(User.rating)).where(
                User.role.in_([UserRole.annotator, UserRole.reviewer]),
                User.status == 'active'
            )
        )
        avg_rating = avg_rating_result.scalar() or 0

        return {
            'total_annotators': sum(status_counts.values()),
            'active_annotators': active_annotators,
            'inactive_annotators': status_counts.get('inactive', 0),
            'total_capacity': total_capacity,
            'active_tasks': active_tasks,
            'available_capacity': total_capacity - active_tasks,
            'utilization_percent': round(utilization, 2),
            'avg_accuracy': round(avg_accuracy, 2),
            'avg_rating': round(avg_rating, 2),
            'timestamp': datetime.utcnow().isoformat()
        }
