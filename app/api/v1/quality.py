"""
Quality Assurance API Endpoints

Provides endpoints for the 4-stage QA pipeline:
1. Automated QA
2. Peer Review
3. Expert Review
4. Consensus Voting
"""

from fastapi import APIRouter, Depends, BackgroundTasks
from sqlalchemy.ext.asyncio import AsyncSession
from uuid import UUID
import logging

from app.db.session import get_db
from app.models.user import User
from app.models.tenant import Tenant
from app.schemas.quality import (
    AutomatedQAResponse,
    PeerReviewRequest,
    PeerReviewResponse,
    ExpertReviewCheckResponse,
    ConsensusVotingRequest,
    ConsensusVotingResponse,
    QAStatusResponse,
    QualityAuditCreate,
    QualityAuditResponse
)
from app.core.tenant import get_current_tenant
from app.core.exceptions import ResourceNotFoundException, ValidationException
from app.api.deps import get_current_user, get_current_annotator
from app.services.quality_control import QualityAssuranceEngine
from app.workers.tasks import run_quality_check as run_quality_check_worker

logger = logging.getLogger(__name__)

router = APIRouter()


@router.post("/annotations/{annotation_id}/automated-qa", response_model=AutomatedQAResponse)
async def run_automated_qa(
    annotation_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    current_tenant: Tenant = Depends(get_current_tenant)
):
    """
    Run automated QA check on an annotation.

    Performs:
    - Completeness check (required fields)
    - Format validation (Pydantic schema)
    - Consistency check (bboxes within bounds)

    Returns overall score and pass/fail result.
    If passed, annotation moves to peer_review stage.
    """
    qa_engine = QualityAssuranceEngine(db)

    try:
        result = await qa_engine.automated_qa_check(annotation_id)

        logger.info(
            f"Automated QA completed for annotation {annotation_id}: "
            f"Score={result['scores']['overall']}, Passed={result['passed']}"
        )

        return AutomatedQAResponse(**result)

    except ResourceNotFoundException as e:
        raise e
    except Exception as e:
        logger.error(f"Automated QA failed for {annotation_id}: {str(e)}", exc_info=True)
        raise ValidationException(f"Automated QA failed: {str(e)}")


@router.post("/annotations/{annotation_id}/automated-qa-async")
async def run_automated_qa_async(
    annotation_id: UUID,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    current_tenant: Tenant = Depends(get_current_tenant)
):
    """
    Trigger automated QA check asynchronously via Celery.

    Use this for batch processing or when immediate response is not needed.
    """
    # Trigger background task
    background_tasks.add_task(
        run_quality_check_worker.delay,
        str(annotation_id)
    )

    logger.info(f"Automated QA queued for annotation {annotation_id}")

    return {
        "annotation_id": str(annotation_id),
        "status": "queued",
        "message": "Automated QA check has been queued for processing"
    }


@router.post("/annotations/{annotation_id}/peer-review", response_model=PeerReviewResponse)
async def assign_peer_review(
    annotation_id: UUID,
    request: PeerReviewRequest = None,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    current_tenant: Tenant = Depends(get_current_tenant)
):
    """
    Assign annotation to peer reviewer.

    Finds a different annotator with same skills to review the work.
    Typically called after automated QA passes.
    """
    qa_engine = QualityAssuranceEngine(db)

    exclude_user_id = request.exclude_user_id if request else None

    try:
        peer_reviewer = await qa_engine.peer_review_assignment(
            annotation_id,
            exclude_user_id=exclude_user_id
        )

        if peer_reviewer:
            logger.info(
                f"Peer review assigned: annotation {annotation_id} -> "
                f"reviewer {peer_reviewer.id}"
            )

            return PeerReviewResponse(
                annotation_id=str(annotation_id),
                peer_reviewer_id=str(peer_reviewer.id),
                peer_reviewer_email=peer_reviewer.email,
                status="assigned",
                message=f"Peer review assigned to {peer_reviewer.email}"
            )
        else:
            logger.warning(f"No peer reviewer available for annotation {annotation_id}")

            return PeerReviewResponse(
                annotation_id=str(annotation_id),
                peer_reviewer_id=None,
                peer_reviewer_email=None,
                status="no_reviewer_available",
                message="No suitable peer reviewer currently available"
            )

    except ResourceNotFoundException as e:
        raise e
    except Exception as e:
        logger.error(f"Peer review assignment failed for {annotation_id}: {str(e)}", exc_info=True)
        raise ValidationException(f"Peer review assignment failed: {str(e)}")


@router.get("/annotations/{annotation_id}/expert-review-check", response_model=ExpertReviewCheckResponse)
async def check_expert_review_required(
    annotation_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    current_tenant: Tenant = Depends(get_current_tenant)
):
    """
    Check if expert review is required for an annotation.

    Expert review triggered when:
    - Peer reviews disagree (>15% score difference)
    - Score is borderline (75-85%)
    """
    qa_engine = QualityAssuranceEngine(db)

    try:
        required = await qa_engine.expert_review_required(annotation_id)

        # Get peer review count
        from app.models.quality_audit import QualityAudit, AuditType
        from sqlalchemy import select, and_

        result = await db.execute(
            select(QualityAudit).where(
                and_(
                    QualityAudit.annotation_id == annotation_id,
                    QualityAudit.audit_type == AuditType.peer_review
                )
            )
        )
        peer_reviews = result.scalars().all()

        reason = None
        if required:
            if len(peer_reviews) >= 2:
                score1 = float(peer_reviews[0].overall_score or 0)
                score2 = float(peer_reviews[1].overall_score or 0)
                diff = abs(score1 - score2)

                if diff > qa_engine.PEER_REVIEW_DISAGREEMENT_THRESHOLD:
                    reason = f"Peer reviews disagree by {diff:.2f}%"
                else:
                    avg = (score1 + score2) / 2
                    reason = f"Borderline score: {avg:.2f}%"

        return ExpertReviewCheckResponse(
            annotation_id=str(annotation_id),
            expert_review_required=required,
            reason=reason,
            peer_review_count=len(peer_reviews)
        )

    except Exception as e:
        logger.error(f"Expert review check failed for {annotation_id}: {str(e)}", exc_info=True)
        raise ValidationException(f"Expert review check failed: {str(e)}")


@router.post("/annotations/{annotation_id}/consensus-voting", response_model=ConsensusVotingResponse)
async def run_consensus_voting(
    annotation_id: UUID,
    request: ConsensusVotingRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    current_tenant: Tenant = Depends(get_current_tenant)
):
    """
    Run consensus voting for an annotation.

    Collects multiple expert opinions and uses majority vote.
    Requires specified number of expert reviews to be completed first.
    """
    qa_engine = QualityAssuranceEngine(db)

    try:
        result = await qa_engine.consensus_voting(
            annotation_id,
            num_experts=request.num_experts
        )

        logger.info(
            f"Consensus voting for annotation {annotation_id}: "
            f"Status={result['status']}"
        )

        response = ConsensusVotingResponse(
            annotation_id=str(annotation_id),
            status=result['status'],
            expert_reviews=result.get('expert_reviews', result.get('received', 0))
        )

        if result['status'] == 'complete':
            response.consensus_passed = result['consensus_passed']
            response.votes = result['votes']
            response.average_score = result['average_score']
            response.next_stage = result['next_stage']
        else:
            response.message = result['message']

        return response

    except Exception as e:
        logger.error(f"Consensus voting failed for {annotation_id}: {str(e)}", exc_info=True)
        raise ValidationException(f"Consensus voting failed: {str(e)}")


@router.get("/annotations/{annotation_id}/qa-status", response_model=QAStatusResponse)
async def get_qa_status(
    annotation_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    current_tenant: Tenant = Depends(get_current_tenant)
):
    """
    Get current QA status and history for an annotation.

    Returns:
    - Current review stage
    - Complete audit history
    - All QA scores and results
    """
    qa_engine = QualityAssuranceEngine(db)

    try:
        status = await qa_engine.get_qa_status(annotation_id)

        return QAStatusResponse(**status)

    except ResourceNotFoundException as e:
        raise e
    except Exception as e:
        logger.error(f"Failed to get QA status for {annotation_id}: {str(e)}", exc_info=True)
        raise ValidationException(f"Failed to get QA status: {str(e)}")


@router.post("/quality-audits", response_model=QualityAuditResponse)
async def create_quality_audit(
    audit_data: QualityAuditCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_annotator),
    current_tenant: Tenant = Depends(get_current_tenant)
):
    """
    Create manual quality audit (for peer or expert reviews).

    Used by reviewers to submit their quality assessment of an annotation.
    Requires annotator or reviewer role.
    """
    from app.models.quality_audit import QualityAudit, AuditType
    from app.models.annotation import Annotation
    from sqlalchemy import select
    from decimal import Decimal

    # Validate audit type
    try:
        audit_type = AuditType[audit_data.audit_type]
    except KeyError:
        raise ValidationException(
            f"Invalid audit_type. Must be one of: {[t.value for t in AuditType]}"
        )

    # Fetch annotation to get task_id
    result = await db.execute(
        select(Annotation).where(Annotation.id == audit_data.annotation_id)
    )
    annotation = result.scalar_one_or_none()

    if not annotation:
        raise ResourceNotFoundException("Annotation")

    # Create audit
    audit = QualityAudit(
        task_id=annotation.task_id,
        annotation_id=audit_data.annotation_id,
        audit_type=audit_type,
        auditor_id=current_user.id,
        overall_score=Decimal(str(audit_data.overall_score)),
        passed=audit_data.passed,
        feedback=audit_data.feedback,
        issues=audit_data.issues or []
    )

    db.add(audit)
    await db.commit()
    await db.refresh(audit)

    logger.info(
        f"Quality audit created: {audit_type.value} for annotation "
        f"{audit_data.annotation_id} by {current_user.id}"
    )

    return QualityAuditResponse(
        id=str(audit.id),
        annotation_id=str(audit.annotation_id),
        task_id=str(audit.task_id),
        audit_type=audit.audit_type.value,
        auditor_id=str(audit.auditor_id) if audit.auditor_id else None,
        overall_score=audit.overall_score,
        passed=audit.passed,
        feedback=audit.feedback,
        created_at=audit.created_at
    )
