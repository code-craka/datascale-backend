"""
Workforce Management API Endpoints

Provides comprehensive workforce management including:
- Annotator availability and capacity tracking
- Performance statistics and analytics
- Task redistribution on churn
- Training recommendations
- Inactive annotator detection
"""

from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks
from sqlalchemy.ext.asyncio import AsyncSession
from uuid import UUID
import logging
from typing import List

from app.db.session import get_db
from app.models.user import User, UserRole
from app.models.tenant import Tenant
from app.schemas.workforce import (
    AvailableAnnotatorsRequest,
    AvailableAnnotatorsResponse,
    AnnotatorProfile,
    AnnotatorStatsResponse,
    ChurnHandlingRequest,
    ChurnHandlingResponse,
    TrainingRecommendation,
    InactiveAnnotatorsRequest,
    InactiveAnnotatorsResponse,
    WorkforceOverviewResponse,
    ReassignTasksRequest,
    UpdateStatsRequest,
    BulkStatsUpdateRequest,
    BulkStatsUpdateResponse
)
from app.core.tenant import get_current_tenant
from app.core.exceptions import ResourceNotFoundException, ValidationException
from app.api.deps import get_current_user
from app.services.workforce import WorkforceManager
from app.workers.tasks import update_annotator_stats_worker

logger = logging.getLogger(__name__)

router = APIRouter()


@router.post("/available", response_model=AvailableAnnotatorsResponse)
async def find_available_annotators(
    request: AvailableAnnotatorsRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    current_tenant: Tenant = Depends(get_current_tenant)
):
    """
    Find available annotators matching criteria.

    Filters by:
    - Required skills (JSONB array matching)
    - Clearance level
    - Minimum accuracy threshold
    - Current capacity (must have available slots)

    Returns annotators ordered by rating and accuracy.
    """
    # Only project managers and admins can query workforce
    if current_user.role not in [UserRole.project_manager, UserRole.admin]:
        raise HTTPException(
            status_code=403,
            detail="Only project managers and admins can access workforce"
        )

    workforce_manager = WorkforceManager(db)

    try:
        annotators = await workforce_manager.find_available_annotators(
            required_skills=request.required_skills,
            clearance_level=request.clearance_level,
            min_accuracy=request.min_accuracy,
            limit=request.limit
        )

        logger.info(
            f"Found {len(annotators)} available annotators for tenant {current_tenant.id}"
        )

        return AvailableAnnotatorsResponse(
            annotators=[AnnotatorProfile(**a) for a in annotators],
            total_count=len(annotators),
            filters_applied={
                'required_skills': request.required_skills,
                'clearance_level': request.clearance_level,
                'min_accuracy': request.min_accuracy
            }
        )

    except Exception as e:
        logger.error(f"Failed to find available annotators: {str(e)}", exc_info=True)
        raise ValidationException(f"Failed to find annotators: {str(e)}")


@router.get("/stats/{annotator_id}", response_model=AnnotatorStatsResponse)
async def get_annotator_stats(
    annotator_id: UUID,
    period_days: int = 30,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    current_tenant: Tenant = Depends(get_current_tenant)
):
    """
    Get performance statistics for an annotator.

    Calculates:
    - Average accuracy (from quality audits)
    - Task completion rate
    - Overall rating
    - Velocity (tasks per hour)
    - Total earnings

    Period: Default 30 days, configurable via query param.
    """
    # Annotators can only view their own stats unless admin/PM
    if current_user.role not in [UserRole.project_manager, UserRole.admin]:
        if str(current_user.id) != str(annotator_id):
            raise HTTPException(
                status_code=403,
                detail="You can only view your own statistics"
            )

    workforce_manager = WorkforceManager(db)

    try:
        stats = await workforce_manager.update_annotator_stats(
            annotator_id=annotator_id,
            period_days=period_days
        )

        return AnnotatorStatsResponse(**stats)

    except ValueError as e:
        raise ResourceNotFoundException(str(e))
    except Exception as e:
        logger.error(f"Failed to get annotator stats: {str(e)}", exc_info=True)
        raise ValidationException(f"Failed to get statistics: {str(e)}")


@router.post("/stats/{annotator_id}/update", response_model=AnnotatorStatsResponse)
async def update_annotator_stats(
    annotator_id: UUID,
    request: UpdateStatsRequest,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    current_tenant: Tenant = Depends(get_current_tenant)
):
    """
    Manually trigger statistics update for an annotator.

    Useful for:
    - Real-time dashboard updates
    - After completing training
    - Performance reviews

    Background task handles the heavy lifting.
    """
    # Admin/PM only
    if current_user.role not in [UserRole.project_manager, UserRole.admin]:
        raise HTTPException(
            status_code=403,
            detail="Only admins and project managers can update statistics"
        )

    workforce_manager = WorkforceManager(db)

    try:
        # Trigger update in background
        background_tasks.add_task(
            update_annotator_stats_worker.delay,
            str(annotator_id),
            request.period_days
        )

        # Return current stats immediately
        stats = await workforce_manager.update_annotator_stats(
            annotator_id=annotator_id,
            period_days=request.period_days
        )

        return AnnotatorStatsResponse(**stats)

    except ValueError as e:
        raise ResourceNotFoundException(str(e))
    except Exception as e:
        logger.error(f"Failed to update annotator stats: {str(e)}", exc_info=True)
        raise ValidationException(f"Failed to update statistics: {str(e)}")


@router.post("/reassign-tasks/{annotator_id}", response_model=ChurnHandlingResponse)
async def reassign_annotator_tasks(
    annotator_id: UUID,
    request: ReassignTasksRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    current_tenant: Tenant = Depends(get_current_tenant)
):
    """
    Reassign all tasks from an annotator.

    Use cases:
    - Annotator leaving/quitting
    - Performance issues (suspension)
    - Detected inactivity
    - Load balancing

    All assigned and in-progress tasks are unassigned and re-queued.
    """
    # Admin/PM only
    if current_user.role not in [UserRole.project_manager, UserRole.admin]:
        raise HTTPException(
            status_code=403,
            detail="Only admins and project managers can reassign tasks"
        )

    workforce_manager = WorkforceManager(db)

    try:
        result = await workforce_manager.handle_annotator_churn(
            annotator_id=annotator_id,
            reason=request.reason
        )

        logger.info(
            f"Reassigned {result['tasks_reassigned']} tasks from annotator {annotator_id} "
            f"(reason: {request.reason})"
        )

        return ChurnHandlingResponse(**result)

    except Exception as e:
        logger.error(f"Failed to reassign tasks: {str(e)}", exc_info=True)
        raise ValidationException(f"Failed to reassign tasks: {str(e)}")


@router.get("/training-recommendations/{annotator_id}", response_model=TrainingRecommendation)
async def get_training_recommendations(
    annotator_id: UUID,
    min_sample_size: int = 10,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    current_tenant: Tenant = Depends(get_current_tenant)
):
    """
    Get training recommendations based on error patterns.

    Analyzes:
    - Quality audits (last 30 days)
    - Task type performance
    - Common error patterns
    - Overall accuracy trends

    Returns specific action items for improvement.
    """
    # Annotators can view their own recommendations, admins/PMs can view all
    if current_user.role not in [UserRole.project_manager, UserRole.admin]:
        if str(current_user.id) != str(annotator_id):
            raise HTTPException(
                status_code=403,
                detail="You can only view your own training recommendations"
            )

    workforce_manager = WorkforceManager(db)

    try:
        recommendations = await workforce_manager.recommend_training(
            annotator_id=annotator_id,
            min_sample_size=min_sample_size
        )

        return TrainingRecommendation(**recommendations)

    except Exception as e:
        logger.error(f"Failed to get training recommendations: {str(e)}", exc_info=True)
        raise ValidationException(f"Failed to get recommendations: {str(e)}")


@router.post("/detect-inactive", response_model=InactiveAnnotatorsResponse)
async def detect_inactive_annotators(
    request: InactiveAnnotatorsRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    current_tenant: Tenant = Depends(get_current_tenant)
):
    """
    Detect inactive annotators.

    Identifies annotators who:
    - Haven't logged in for N days
    - May have active task assignments
    - Should have tasks reassigned

    Default threshold: 7 days.
    """
    # Admin/PM only
    if current_user.role not in [UserRole.project_manager, UserRole.admin]:
        raise HTTPException(
            status_code=403,
            detail="Only admins and project managers can detect inactive annotators"
        )

    workforce_manager = WorkforceManager(db)

    try:
        inactive_list = await workforce_manager.detect_inactive_annotators(
            inactive_days=request.inactive_days
        )

        logger.info(
            f"Detected {len(inactive_list)} inactive annotators "
            f"({request.inactive_days}+ days)"
        )

        return InactiveAnnotatorsResponse(
            inactive_annotators=inactive_list,
            total_count=len(inactive_list),
            inactive_days_threshold=request.inactive_days
        )

    except Exception as e:
        logger.error(f"Failed to detect inactive annotators: {str(e)}", exc_info=True)
        raise ValidationException(f"Failed to detect inactive annotators: {str(e)}")


@router.get("/overview", response_model=WorkforceOverviewResponse)
async def get_workforce_overview(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    current_tenant: Tenant = Depends(get_current_tenant)
):
    """
    Get high-level workforce statistics.

    Provides:
    - Total annotators (by status)
    - Total/available capacity
    - Utilization percentage
    - Average accuracy and rating

    Real-time snapshot of workforce health.
    """
    # Admin/PM only
    if current_user.role not in [UserRole.project_manager, UserRole.admin]:
        raise HTTPException(
            status_code=403,
            detail="Only admins and project managers can view workforce overview"
        )

    workforce_manager = WorkforceManager(db)

    try:
        overview = await workforce_manager.get_workforce_overview()

        logger.info(
            f"Workforce overview: {overview['active_annotators']} active, "
            f"{overview['utilization_percent']:.1f}% utilization"
        )

        return WorkforceOverviewResponse(**overview)

    except Exception as e:
        logger.error(f"Failed to get workforce overview: {str(e)}", exc_info=True)
        raise ValidationException(f"Failed to get overview: {str(e)}")


@router.post("/bulk-update-stats", response_model=BulkStatsUpdateResponse)
async def bulk_update_annotator_stats(
    request: BulkStatsUpdateRequest,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    current_tenant: Tenant = Depends(get_current_tenant)
):
    """
    Bulk update statistics for multiple annotators.

    Use cases:
    - Periodic stats refresh (via Celery beat)
    - After major quality audits
    - End of billing period

    Runs in background for all active annotators if no IDs specified.
    """
    # Admin only
    if current_user.role != UserRole.admin:
        raise HTTPException(
            status_code=403,
            detail="Only admins can trigger bulk statistics updates"
        )

    workforce_manager = WorkforceManager(db)

    try:
        from sqlalchemy import select
        from app.models.user import User

        # Get annotator IDs to update
        if request.annotator_ids:
            annotator_ids = [UUID(aid) for aid in request.annotator_ids]
        else:
            # Get all active annotators
            result = await db.execute(
                select(User.id).where(
                    User.role.in_([UserRole.annotator, UserRole.reviewer]),
                    User.status == 'active'
                )
            )
            annotator_ids = [row[0] for row in result.all()]

        # Trigger background updates
        updated_count = 0
        failed_count = 0

        for annotator_id in annotator_ids:
            try:
                background_tasks.add_task(
                    update_annotator_stats_worker.delay,
                    str(annotator_id),
                    request.period_days
                )
                updated_count += 1
            except Exception as e:
                logger.error(f"Failed to queue stats update for {annotator_id}: {str(e)}")
                failed_count += 1

        from datetime import datetime

        logger.info(
            f"Bulk stats update queued: {updated_count} annotators "
            f"(period={request.period_days} days)"
        )

        return BulkStatsUpdateResponse(
            updated_count=updated_count,
            failed_count=failed_count,
            total_annotators=len(annotator_ids),
            period_days=request.period_days,
            timestamp=datetime.utcnow().isoformat()
        )

    except Exception as e:
        logger.error(f"Failed to bulk update stats: {str(e)}", exc_info=True)
        raise ValidationException(f"Failed to bulk update: {str(e)}")
