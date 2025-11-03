"""
Audit Logging Service

Provides comprehensive audit logging for security, compliance, and quality tracking.
"""

import logging
from typing import Optional, Dict, Any
from uuid import UUID
from datetime import datetime
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.audit_log import AuditLog

logger = logging.getLogger(__name__)


class AuditLogger:
    """
    Service for creating audit log entries.
    """

    def __init__(self, db: AsyncSession):
        self.db = db

    async def log_quality_check(
        self,
        annotation_id: UUID,
        task_id: UUID,
        user_id: Optional[UUID],
        tenant_id: UUID,
        audit_type: str,
        result: Dict[str, Any],
        ip_address: Optional[str] = None
    ) -> AuditLog:
        """
        Log quality assurance check.

        Args:
            annotation_id: Annotation being checked
            task_id: Associated task
            user_id: User performing the check (None for automated)
            tenant_id: Tenant ID
            audit_type: Type of QA (automated, peer_review, expert_review, consensus)
            result: QA result dictionary
            ip_address: Client IP address

        Returns:
            Created AuditLog entry
        """
        audit = AuditLog(
            tenant_id=tenant_id,
            user_id=user_id,
            action=f"quality_check_{audit_type}",
            resource_type="annotation",
            resource_id=annotation_id,
            new_values={
                "task_id": str(task_id),
                "audit_type": audit_type,
                "scores": result.get("scores", {}),
                "passed": result.get("passed"),
                "issues": result.get("issues", [])
            },
            metadata={
                "timestamp": datetime.utcnow().isoformat(),
                "audit_type": audit_type
            },
            ip_address=ip_address
        )

        self.db.add(audit)
        await self.db.commit()

        logger.info(
            f"Audit log created: {audit_type} for annotation {annotation_id} "
            f"by user {user_id}"
        )

        return audit

    async def log_peer_review_assignment(
        self,
        annotation_id: UUID,
        task_id: UUID,
        original_annotator_id: UUID,
        peer_reviewer_id: UUID,
        tenant_id: UUID,
        ip_address: Optional[str] = None
    ) -> AuditLog:
        """Log peer review assignment."""
        audit = AuditLog(
            tenant_id=tenant_id,
            user_id=original_annotator_id,
            action="peer_review_assigned",
            resource_type="annotation",
            resource_id=annotation_id,
            new_values={
                "task_id": str(task_id),
                "peer_reviewer_id": str(peer_reviewer_id)
            },
            metadata={
                "timestamp": datetime.utcnow().isoformat(),
                "action_type": "peer_review_assignment"
            },
            ip_address=ip_address
        )

        self.db.add(audit)
        await self.db.commit()

        logger.info(
            f"Audit log: Peer review assigned for annotation {annotation_id} "
            f"to reviewer {peer_reviewer_id}"
        )

        return audit

    async def log_consensus_decision(
        self,
        annotation_id: UUID,
        task_id: UUID,
        tenant_id: UUID,
        consensus_result: Dict[str, Any],
        ip_address: Optional[str] = None
    ) -> AuditLog:
        """Log consensus voting decision."""
        audit = AuditLog(
            tenant_id=tenant_id,
            user_id=None,  # System action
            action="consensus_decision",
            resource_type="annotation",
            resource_id=annotation_id,
            new_values={
                "task_id": str(task_id),
                "consensus_passed": consensus_result.get("consensus_passed"),
                "votes": consensus_result.get("votes"),
                "average_score": consensus_result.get("average_score")
            },
            metadata={
                "timestamp": datetime.utcnow().isoformat(),
                "action_type": "consensus_voting",
                "expert_reviews_count": consensus_result.get("expert_reviews", 0)
            },
            ip_address=ip_address
        )

        self.db.add(audit)
        await self.db.commit()

        logger.info(
            f"Audit log: Consensus decision for annotation {annotation_id} - "
            f"Passed: {consensus_result.get('consensus_passed')}"
        )

        return audit

    async def log_task_assignment(
        self,
        task_id: UUID,
        annotator_id: UUID,
        tenant_id: UUID,
        priority: int,
        ip_address: Optional[str] = None
    ) -> AuditLog:
        """Log task assignment to annotator."""
        audit = AuditLog(
            tenant_id=tenant_id,
            user_id=annotator_id,
            action="task_assigned",
            resource_type="task",
            resource_id=task_id,
            new_values={
                "annotator_id": str(annotator_id),
                "priority": priority,
                "assigned_at": datetime.utcnow().isoformat()
            },
            metadata={
                "timestamp": datetime.utcnow().isoformat(),
                "action_type": "task_assignment"
            },
            ip_address=ip_address
        )

        self.db.add(audit)
        await self.db.commit()

        logger.info(
            f"Audit log: Task {task_id} assigned to annotator {annotator_id}"
        )

        return audit

    async def log_annotation_created(
        self,
        annotation_id: UUID,
        task_id: UUID,
        user_id: UUID,
        tenant_id: UUID,
        annotation_type: str,
        time_spent: Optional[int] = None,
        ip_address: Optional[str] = None
    ) -> AuditLog:
        """Log annotation creation."""
        audit = AuditLog(
            tenant_id=tenant_id,
            user_id=user_id,
            action="annotation_created",
            resource_type="annotation",
            resource_id=annotation_id,
            new_values={
                "task_id": str(task_id),
                "annotation_type": annotation_type,
                "time_spent_seconds": time_spent
            },
            metadata={
                "timestamp": datetime.utcnow().isoformat(),
                "action_type": "annotation_creation"
            },
            ip_address=ip_address
        )

        self.db.add(audit)
        await self.db.commit()

        logger.info(
            f"Audit log: Annotation {annotation_id} created by user {user_id}"
        )

        return audit

    async def log_data_access(
        self,
        user_id: UUID,
        tenant_id: UUID,
        resource_type: str,
        resource_id: UUID,
        action: str,
        ip_address: Optional[str] = None,
        user_agent: Optional[str] = None
    ) -> AuditLog:
        """
        Log data access for compliance (GDPR, SOC2, etc.).

        Args:
            user_id: User accessing data
            tenant_id: Tenant ID
            resource_type: Type of resource (task, annotation, project, etc.)
            resource_id: Resource UUID
            action: Action performed (view, download, export, etc.)
            ip_address: Client IP
            user_agent: Client user agent
        """
        audit = AuditLog(
            tenant_id=tenant_id,
            user_id=user_id,
            action=f"data_access_{action}",
            resource_type=resource_type,
            resource_id=resource_id,
            metadata={
                "timestamp": datetime.utcnow().isoformat(),
                "action_type": "data_access",
                "access_action": action
            },
            ip_address=ip_address,
            user_agent=user_agent
        )

        self.db.add(audit)
        await self.db.commit()

        logger.debug(
            f"Audit log: Data access - User {user_id} performed {action} "
            f"on {resource_type} {resource_id}"
        )

        return audit
