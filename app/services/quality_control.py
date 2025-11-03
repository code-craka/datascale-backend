"""
Quality Assurance Engine

4-stage quality control pipeline:
1. Automated QA - Completeness, format, consistency checks
2. Peer Review - Different annotator reviews work
3. Expert Review - Triggered when peer reviews disagree
4. Consensus Voting - Get 3 expert opinions for critical disagreements
"""

import logging
from typing import Optional, List, Dict, Any, Tuple
from datetime import datetime
from uuid import UUID
from decimal import Decimal
from sqlalchemy import select, and_, func, or_
from sqlalchemy.ext.asyncio import AsyncSession
from pydantic import BaseModel, ValidationError

from app.models.annotation import Annotation
from app.models.quality_audit import QualityAudit, AuditType
from app.models.task import Task, ReviewStage, TaskStatus
from app.models.user import User, UserRole
from app.core.exceptions import (
    ResourceNotFoundException,
    ValidationException
)
from app.services.audit_logger import AuditLogger

logger = logging.getLogger(__name__)


# Validation schemas for annotation data
class BoundingBox(BaseModel):
    """Bounding box annotation validation."""
    x: float
    y: float
    width: float
    height: float

    def is_valid_within_bounds(self, image_width: int, image_height: int) -> bool:
        """Check if bbox is within image bounds."""
        return (
            self.x >= 0 and
            self.y >= 0 and
            self.x + self.width <= image_width and
            self.y + self.height <= image_height and
            self.width > 0 and
            self.height > 0
        )


class AnnotationItem(BaseModel):
    """Single annotation item validation."""
    id: str
    label: str
    bbox: Optional[BoundingBox] = None
    confidence: Optional[float] = None
    attributes: Optional[Dict[str, Any]] = None


class AnnotationDataSchema(BaseModel):
    """Full annotation data validation."""
    type: str
    annotations: List[AnnotationItem]
    image: Dict[str, Any]
    version: Optional[int] = 1
    time_spent_seconds: Optional[int] = None


class QualityAssuranceEngine:
    """
    Manages the 4-stage quality assurance pipeline for annotations.
    """

    # Quality thresholds
    AUTOMATED_QA_PASS_THRESHOLD = 80.0  # Overall score must be >= 80%
    PEER_REVIEW_DISAGREEMENT_THRESHOLD = 15.0  # Score difference > 15% triggers expert
    BORDERLINE_SCORE_MIN = 75.0
    BORDERLINE_SCORE_MAX = 85.0

    def __init__(self, db: AsyncSession):
        self.db = db

    async def automated_qa_check(
        self,
        annotation_id: UUID,
        required_fields: Optional[List[str]] = None
    ) -> Dict[str, Any]:
        """
        Stage 1: Automated QA Check

        Performs:
        - Completeness check (required fields present)
        - Format validation (Pydantic schema)
        - Consistency check (bounding boxes within image bounds)

        Args:
            annotation_id: UUID of annotation to check
            required_fields: List of required field names (optional)

        Returns:
            Dict with scores and pass/fail result

        Raises:
            ResourceNotFoundException: If annotation not found
        """
        # Fetch annotation
        result = await self.db.execute(
            select(Annotation).where(Annotation.id == annotation_id)
        )
        annotation = result.scalar_one_or_none()

        if not annotation:
            raise ResourceNotFoundException("Annotation")

        annotation_data = annotation.annotation_data or {}

        # Initialize scores
        completeness_score = 0.0
        format_score = 0.0
        consistency_score = 0.0
        issues = []

        # 1. COMPLETENESS CHECK
        completeness_score, completeness_issues = self._check_completeness(
            annotation_data,
            required_fields or ['type', 'annotations', 'image']
        )
        issues.extend(completeness_issues)

        # 2. FORMAT VALIDATION
        format_score, format_issues = self._check_format(annotation_data)
        issues.extend(format_issues)

        # 3. CONSISTENCY CHECK
        consistency_score, consistency_issues = self._check_consistency(annotation_data)
        issues.extend(consistency_issues)

        # Calculate overall score (weighted average)
        overall_score = (
            completeness_score * 0.4 +  # 40% weight
            format_score * 0.3 +          # 30% weight
            consistency_score * 0.3       # 30% weight
        )

        # Determine pass/fail
        passed = overall_score >= self.AUTOMATED_QA_PASS_THRESHOLD

        # Create quality audit record
        audit = QualityAudit(
            task_id=annotation.task_id,
            annotation_id=annotation_id,
            audit_type=AuditType.automated,
            completeness_score=Decimal(str(round(completeness_score, 2))),
            accuracy_score=Decimal(str(round(format_score, 2))),
            consistency_score=Decimal(str(round(consistency_score, 2))),
            overall_score=Decimal(str(round(overall_score, 2))),
            passed=passed,
            issues=issues,
            feedback=self._generate_feedback(issues, overall_score)
        )

        self.db.add(audit)

        # Update task review stage
        task_result = await self.db.execute(
            select(Task).where(Task.id == annotation.task_id)
        )
        task = task_result.scalar_one_or_none()

        if task:
            if passed:
                task.review_stage = ReviewStage.peer_review
            else:
                task.review_stage = ReviewStage.rejected
                task.status = TaskStatus.failed

        await self.db.commit()
        await self.db.refresh(audit)

        # Audit logging
        audit_logger = AuditLogger(self.db)
        await audit_logger.log_quality_check(
            annotation_id=annotation_id,
            task_id=annotation.task_id,
            user_id=None,  # Automated check
            tenant_id=task.tenant_id if task else None,
            audit_type="automated",
            result={
                "scores": {
                    "completeness": completeness_score,
                    "format": format_score,
                    "consistency": consistency_score,
                    "overall": overall_score
                },
                "passed": passed,
                "issues": issues
            }
        )

        logger.info(
            f"Automated QA for annotation {annotation_id}: "
            f"Score={overall_score:.2f}, Passed={passed}"
        )

        return {
            "annotation_id": str(annotation_id),
            "audit_type": "automated",
            "scores": {
                "completeness": round(completeness_score, 2),
                "format": round(format_score, 2),
                "consistency": round(consistency_score, 2),
                "overall": round(overall_score, 2)
            },
            "passed": passed,
            "issues": issues,
            "feedback": audit.feedback,
            "next_stage": "peer_review" if passed else "rejected"
        }

    def _check_completeness(
        self,
        data: Dict[str, Any],
        required_fields: List[str]
    ) -> Tuple[float, List[str]]:
        """Check if all required fields are present and non-empty."""
        issues = []
        present_count = 0

        for field in required_fields:
            if field in data and data[field]:
                # Check if it's not just an empty list/dict
                if isinstance(data[field], (list, dict)):
                    if len(data[field]) > 0:
                        present_count += 1
                    else:
                        issues.append(f"Required field '{field}' is empty")
                else:
                    present_count += 1
            else:
                issues.append(f"Required field '{field}' is missing")

        score = (present_count / len(required_fields)) * 100 if required_fields else 100

        return score, issues

    def _check_format(self, data: Dict[str, Any]) -> Tuple[float, List[str]]:
        """Validate annotation data against Pydantic schema."""
        issues = []

        try:
            # Validate using Pydantic schema
            validated = AnnotationDataSchema(**data)

            # Additional checks
            if not validated.annotations:
                issues.append("No annotations provided")
                return 0.0, issues

            # Check each annotation item
            invalid_count = 0
            for idx, item in enumerate(validated.annotations):
                if not item.label:
                    issues.append(f"Annotation {idx}: Missing label")
                    invalid_count += 1

                if item.confidence and (item.confidence < 0 or item.confidence > 1):
                    issues.append(f"Annotation {idx}: Invalid confidence value")
                    invalid_count += 1

            # Calculate score based on valid annotations
            total = len(validated.annotations)
            valid = total - invalid_count
            score = (valid / total) * 100 if total > 0 else 0

            return score, issues

        except ValidationError as e:
            # Pydantic validation failed
            for error in e.errors():
                field = '.'.join(str(x) for x in error['loc'])
                issues.append(f"Format error in '{field}': {error['msg']}")

            return 0.0, issues

    def _check_consistency(self, data: Dict[str, Any]) -> Tuple[float, List[str]]:
        """Check logical consistency (e.g., bboxes within image bounds)."""
        issues = []

        try:
            validated = AnnotationDataSchema(**data)

            # Get image dimensions
            image_info = validated.image
            image_width = image_info.get('width', 0)
            image_height = image_info.get('height', 0)

            if image_width <= 0 or image_height <= 0:
                issues.append("Invalid image dimensions")
                return 0.0, issues

            # Check each annotation
            invalid_count = 0
            total_annotations = len(validated.annotations)

            for idx, item in enumerate(validated.annotations):
                if item.bbox:
                    if not item.bbox.is_valid_within_bounds(image_width, image_height):
                        issues.append(
                            f"Annotation {idx}: Bounding box out of image bounds"
                        )
                        invalid_count += 1

            # Calculate score
            valid = total_annotations - invalid_count
            score = (valid / total_annotations) * 100 if total_annotations > 0 else 100

            return score, issues

        except Exception as e:
            issues.append(f"Consistency check error: {str(e)}")
            return 0.0, issues

    def _generate_feedback(self, issues: List[str], overall_score: float) -> str:
        """Generate human-readable feedback."""
        if not issues:
            return f"Excellent work! Overall quality score: {overall_score:.2f}%"

        feedback_parts = [f"Overall quality score: {overall_score:.2f}%"]

        if overall_score >= self.AUTOMATED_QA_PASS_THRESHOLD:
            feedback_parts.append("Annotation passed automated QA.")
        else:
            feedback_parts.append("Annotation failed automated QA.")

        if issues:
            feedback_parts.append("\nIssues found:")
            for issue in issues[:5]:  # Limit to first 5 issues
                feedback_parts.append(f"- {issue}")

            if len(issues) > 5:
                feedback_parts.append(f"... and {len(issues) - 5} more issues")

        return "\n".join(feedback_parts)

    async def peer_review_assignment(
        self,
        annotation_id: UUID,
        exclude_user_id: Optional[UUID] = None
    ) -> Optional[User]:
        """
        Stage 2: Assign annotation to peer reviewer

        Finds a different annotator with same skills for peer review.

        Args:
            annotation_id: UUID of annotation to review
            exclude_user_id: User ID to exclude (original annotator)

        Returns:
            Assigned peer reviewer User object or None
        """
        # Fetch annotation
        result = await self.db.execute(
            select(Annotation).where(Annotation.id == annotation_id)
        )
        annotation = result.scalar_one_or_none()

        if not annotation:
            raise ResourceNotFoundException("Annotation")

        # Get original annotator if not provided
        if not exclude_user_id:
            exclude_user_id = annotation.user_id

        # Fetch original annotator to get required skills
        original_annotator_result = await self.db.execute(
            select(User).where(User.id == exclude_user_id)
        )
        original_annotator = original_annotator_result.scalar_one_or_none()

        if not original_annotator or not original_annotator.skills:
            logger.warning(f"Original annotator {exclude_user_id} has no skills defined")
            required_skills = []
        else:
            required_skills = original_annotator.skills

        # Find peer reviewers with same skills
        query = select(User).where(
            and_(
                User.role.in_([UserRole.annotator, UserRole.reviewer]),
                User.id != exclude_user_id,
                User.status == 'active'
            )
        )

        # Filter by skills if available
        if required_skills:
            for skill in required_skills[:3]:  # Match on first 3 skills
                query = query.where(
                    func.jsonb_path_exists(
                        User.skills,
                        f'$[*] ? (@ == "{skill}")'
                    )
                )

        # Order by rating
        query = query.order_by(User.rating.desc()).limit(10)

        peer_result = await self.db.execute(query)
        potential_peers = peer_result.scalars().all()

        if not potential_peers:
            logger.warning(f"No peer reviewers found for annotation {annotation_id}")
            return None

        # Select first available peer
        peer_reviewer = potential_peers[0]

        # Update annotation with reviewer
        annotation.reviewed_by = peer_reviewer.id
        annotation.review_status = 'peer_review_assigned'

        # Update task stage
        task_result = await self.db.execute(
            select(Task).where(Task.id == annotation.task_id)
        )
        task = task_result.scalar_one_or_none()

        if task:
            task.review_stage = ReviewStage.peer_review

        await self.db.commit()

        logger.info(
            f"Peer review assigned: annotation {annotation_id} -> "
            f"reviewer {peer_reviewer.id}"
        )

        return peer_reviewer

    async def expert_review_required(
        self,
        annotation_id: UUID
    ) -> bool:
        """
        Stage 3: Determine if expert review is needed

        Expert review triggered when:
        - Peer reviews disagree (>15% score difference)
        - Score is borderline (75-85%)

        Args:
            annotation_id: UUID of annotation

        Returns:
            bool: True if expert review required
        """
        # Fetch all peer review audits for this annotation
        result = await self.db.execute(
            select(QualityAudit).where(
                and_(
                    QualityAudit.annotation_id == annotation_id,
                    QualityAudit.audit_type == AuditType.peer_review
                )
            ).order_by(QualityAudit.created_at.desc())
        )
        peer_reviews = result.scalars().all()

        if len(peer_reviews) < 2:
            # Not enough peer reviews yet
            return False

        # Get latest two peer reviews
        review1 = peer_reviews[0]
        review2 = peer_reviews[1]

        score1 = float(review1.overall_score or 0)
        score2 = float(review2.overall_score or 0)

        # Check for disagreement
        score_difference = abs(score1 - score2)

        if score_difference > self.PEER_REVIEW_DISAGREEMENT_THRESHOLD:
            logger.info(
                f"Expert review required for annotation {annotation_id}: "
                f"Peer reviews disagree by {score_difference:.2f}%"
            )
            return True

        # Check for borderline scores
        avg_score = (score1 + score2) / 2

        if self.BORDERLINE_SCORE_MIN <= avg_score <= self.BORDERLINE_SCORE_MAX:
            logger.info(
                f"Expert review required for annotation {annotation_id}: "
                f"Borderline score {avg_score:.2f}%"
            )
            return True

        return False

    async def consensus_voting(
        self,
        annotation_id: UUID,
        num_experts: int = 3
    ) -> Dict[str, Any]:
        """
        Stage 4: Consensus Voting

        Get multiple expert opinions and use majority vote.

        Args:
            annotation_id: UUID of annotation
            num_experts: Number of expert opinions to collect (default: 3)

        Returns:
            Dict with consensus result
        """
        # Fetch all expert review audits for this annotation
        result = await self.db.execute(
            select(QualityAudit).where(
                and_(
                    QualityAudit.annotation_id == annotation_id,
                    QualityAudit.audit_type == AuditType.expert_review
                )
            ).order_by(QualityAudit.created_at.desc()).limit(num_experts)
        )
        expert_reviews = result.scalars().all()

        if len(expert_reviews) < num_experts:
            return {
                "status": "pending",
                "message": f"Waiting for {num_experts - len(expert_reviews)} more expert reviews",
                "received": len(expert_reviews),
                "required": num_experts
            }

        # Count votes
        passed_votes = sum(1 for review in expert_reviews if review.passed)
        failed_votes = len(expert_reviews) - passed_votes

        # Majority decision
        consensus_passed = passed_votes > failed_votes

        # Calculate average scores
        avg_overall = sum(float(r.overall_score or 0) for r in expert_reviews) / len(expert_reviews)

        # Create consensus audit record
        consensus_audit = QualityAudit(
            task_id=expert_reviews[0].task_id,
            annotation_id=annotation_id,
            audit_type=AuditType.consensus,
            overall_score=Decimal(str(round(avg_overall, 2))),
            passed=consensus_passed,
            issues=[],
            feedback=f"Consensus vote: {passed_votes} passed, {failed_votes} failed. "
                    f"Average score: {avg_overall:.2f}%"
        )

        self.db.add(consensus_audit)

        # Update task based on consensus
        annotation_result = await self.db.execute(
            select(Annotation).where(Annotation.id == annotation_id)
        )
        annotation = annotation_result.scalar_one_or_none()

        if annotation:
            task_result = await self.db.execute(
                select(Task).where(Task.id == annotation.task_id)
            )
            task = task_result.scalar_one_or_none()

            if task:
                if consensus_passed:
                    task.review_stage = ReviewStage.approved
                    task.status = TaskStatus.completed
                    task.quality_score = Decimal(str(round(avg_overall, 2)))
                else:
                    task.review_stage = ReviewStage.rejected
                    task.status = TaskStatus.failed

        await self.db.commit()

        logger.info(
            f"Consensus voting complete for annotation {annotation_id}: "
            f"Passed={consensus_passed}, Score={avg_overall:.2f}"
        )

        return {
            "status": "complete",
            "consensus_passed": consensus_passed,
            "votes": {
                "passed": passed_votes,
                "failed": failed_votes
            },
            "average_score": round(avg_overall, 2),
            "expert_reviews": len(expert_reviews),
            "next_stage": "approved" if consensus_passed else "rejected"
        }

    async def get_qa_status(self, annotation_id: UUID) -> Dict[str, Any]:
        """
        Get current QA status for an annotation.

        Args:
            annotation_id: UUID of annotation

        Returns:
            Dict with current QA status and history
        """
        # Fetch all audits for this annotation
        result = await self.db.execute(
            select(QualityAudit).where(
                QualityAudit.annotation_id == annotation_id
            ).order_by(QualityAudit.created_at.asc())
        )
        audits = result.scalars().all()

        # Fetch annotation and task
        annotation_result = await self.db.execute(
            select(Annotation).where(Annotation.id == annotation_id)
        )
        annotation = annotation_result.scalar_one_or_none()

        if not annotation:
            raise ResourceNotFoundException("Annotation")

        task_result = await self.db.execute(
            select(Task).where(Task.id == annotation.task_id)
        )
        task = task_result.scalar_one_or_none()

        # Build status response
        audit_history = []
        for audit in audits:
            audit_history.append({
                "audit_type": audit.audit_type.value,
                "overall_score": float(audit.overall_score or 0),
                "passed": audit.passed,
                "created_at": audit.created_at.isoformat() if audit.created_at else None
            })

        return {
            "annotation_id": str(annotation_id),
            "current_stage": task.review_stage.value if task else None,
            "review_status": annotation.review_status,
            "audit_history": audit_history,
            "total_audits": len(audits)
        }
