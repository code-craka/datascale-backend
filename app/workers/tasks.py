from celery import Task
from app.workers.celery_app import celery_app
import logging
from uuid import UUID
import asyncio

logger = logging.getLogger(__name__)


@celery_app.task(bind=True, name="process_task_queue")
def process_task_queue(self: Task):
    """
    Periodic task to process queued tasks and assign to annotators.
    Runs every 10 seconds via Celery Beat.
    """
    logger.info("Processing task queue...")

    try:
        # Import here to avoid circular imports
        from app.db.session import SessionLocal
        from app.services.task_routing import TaskRouter

        # Create sync session for Celery
        db = SessionLocal()

        try:
            # Create async event loop for async operations
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)

            async def process_batch():
                """Async wrapper for queue processing."""
                from app.db.session import AsyncSessionLocal

                async with AsyncSessionLocal() as async_db:
                    router = TaskRouter(async_db)
                    stats = await router.process_queue_batch(batch_size=10)
                    return stats

            # Run async task
            stats = loop.run_until_complete(process_batch())
            loop.close()

            logger.info(
                f"Queue processed: {stats['assigned']} assigned, "
                f"{stats['no_annotator']} waiting, "
                f"{stats['failed']} failed"
            )

            return {
                "status": "success",
                "stats": stats
            }

        finally:
            db.close()

    except Exception as e:
        logger.error(f"Failed to process task queue: {str(e)}", exc_info=True)

        # Retry with exponential backoff
        raise self.retry(
            exc=e,
            countdown=60,  # Wait 1 minute before retry
            max_retries=5
        )


@celery_app.task(bind=True, name="assign_task_to_annotator")
def assign_task_to_annotator(self: Task, task_id: str):
    """
    Background task to assign a specific task to best available annotator.

    Args:
        task_id: UUID string of task to assign

    Returns:
        Dict with assignment status and annotator info
    """
    logger.info(f"Assigning task {task_id} to annotator...")

    try:
        # Import here to avoid circular imports
        from app.db.session import SessionLocal
        from app.services.task_routing import TaskRouter

        # Create sync session for Celery
        db = SessionLocal()

        try:
            task_uuid = UUID(task_id)

            # Create async event loop
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)

            async def assign():
                """Async wrapper for task assignment."""
                from app.db.session import AsyncSessionLocal

                async with AsyncSessionLocal() as async_db:
                    router = TaskRouter(async_db)
                    annotator = await router.assign_task_to_annotator(task_uuid)
                    return annotator

            # Run async task
            annotator = loop.run_until_complete(assign())
            loop.close()

            if annotator:
                logger.info(
                    f"Task {task_id} assigned to annotator {annotator.id}"
                )

                # Send WebSocket notification (if available)
                try:
                    from app.websockets.manager import notify_task_assigned
                    loop = asyncio.new_event_loop()
                    asyncio.set_event_loop(loop)
                    loop.run_until_complete(
                        notify_task_assigned(annotator.id, task_uuid)
                    )
                    loop.close()
                except ImportError:
                    logger.debug("WebSocket manager not available")

                return {
                    "status": "success",
                    "task_id": task_id,
                    "annotator_id": str(annotator.id),
                    "annotator_email": annotator.email
                }
            else:
                logger.warning(f"No suitable annotator found for task {task_id}")
                return {
                    "status": "no_annotator",
                    "task_id": task_id
                }

        finally:
            db.close()

    except Exception as e:
        logger.error(
            f"Failed to assign task {task_id}: {str(e)}",
            exc_info=True
        )

        # Retry with exponential backoff
        raise self.retry(
            exc=e,
            countdown=300,  # Wait 5 minutes before retry
            max_retries=10
        )


@celery_app.task(bind=True, name="run_quality_check")
def run_quality_check(self: Task, annotation_id: str):
    """
    Background task to run quality assurance pipeline.

    Executes automated QA check and determines next steps:
    - If passed: Trigger peer review assignment
    - If failed: Mark annotation as rejected

    Args:
        annotation_id: UUID string of annotation to check

    Returns:
        Dict with QA results
    """
    logger.info(f"Running quality check for annotation {annotation_id}...")

    try:
        # Import here to avoid circular imports
        from app.db.session import SessionLocal
        from app.services.quality_control import QualityAssuranceEngine
        from uuid import UUID

        # Create sync session for Celery
        db = SessionLocal()

        try:
            annotation_uuid = UUID(annotation_id)

            # Create async event loop
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)

            async def run_qa():
                """Async wrapper for QA check."""
                from app.db.session import AsyncSessionLocal

                async with AsyncSessionLocal() as async_db:
                    qa_engine = QualityAssuranceEngine(async_db)
                    result = await qa_engine.automated_qa_check(annotation_uuid)
                    return result

            # Run async task
            result = loop.run_until_complete(run_qa())
            loop.close()

            logger.info(
                f"Automated QA completed for annotation {annotation_id}: "
                f"Score={result['scores']['overall']}, Passed={result['passed']}"
            )

            # If passed, trigger peer review assignment
            if result['passed']:
                async def assign_peer():
                    """Async wrapper for peer review assignment."""
                    from app.db.session import AsyncSessionLocal

                    async with AsyncSessionLocal() as async_db:
                        qa_engine = QualityAssuranceEngine(async_db)
                        peer = await qa_engine.peer_review_assignment(annotation_uuid)
                        return peer

                loop = asyncio.new_event_loop()
                asyncio.set_event_loop(loop)
                peer_reviewer = loop.run_until_complete(assign_peer())
                loop.close()

                if peer_reviewer:
                    result['peer_reviewer_assigned'] = str(peer_reviewer.id)
                    logger.info(
                        f"Peer review assigned for annotation {annotation_id} "
                        f"to {peer_reviewer.email}"
                    )

                    # Send WebSocket notification (if available)
                    try:
                        from app.websockets.manager import notify_quality_check_complete
                        loop = asyncio.new_event_loop()
                        asyncio.set_event_loop(loop)
                        loop.run_until_complete(
                            notify_quality_check_complete(
                                annotation_uuid,
                                peer_reviewer.id,
                                result
                            )
                        )
                        loop.close()
                    except ImportError:
                        logger.debug("WebSocket manager not available")

            return {
                "status": "success",
                "annotation_id": annotation_id,
                "qa_result": result
            }

        finally:
            db.close()

    except Exception as e:
        logger.error(
            f"Quality check failed for annotation {annotation_id}: {str(e)}",
            exc_info=True
        )

        # Retry with exponential backoff
        raise self.retry(
            exc=e,
            countdown=300,  # Wait 5 minutes before retry
            max_retries=3
        )


@celery_app.task(bind=True, name="update_annotator_stats")
def update_annotator_stats_worker(self: Task, annotator_id: str, period_days: int = 30):
    """
    Background task to update annotator statistics.

    Calculates:
    - Average accuracy from quality audits
    - Task completion rate
    - Overall rating
    - Velocity (tasks per hour)
    - Total earnings

    Args:
        annotator_id: UUID string of annotator
        period_days: Period to calculate stats (default 30 days)

    Returns:
        Dict with updated statistics
    """
    logger.info(f"Updating stats for annotator {annotator_id} (period={period_days} days)...")

    try:
        # Import here to avoid circular imports
        from app.db.session import SessionLocal
        from app.services.workforce import WorkforceManager
        from uuid import UUID

        # Create sync session for Celery
        db = SessionLocal()

        try:
            annotator_uuid = UUID(annotator_id)

            # Create async event loop
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)

            async def update_stats():
                """Async wrapper for stats update."""
                from app.db.session import AsyncSessionLocal

                async with AsyncSessionLocal() as async_db:
                    workforce_manager = WorkforceManager(async_db)
                    stats = await workforce_manager.update_annotator_stats(
                        annotator_id=annotator_uuid,
                        period_days=period_days
                    )
                    return stats

            # Run async task
            stats = loop.run_until_complete(update_stats())
            loop.close()

            logger.info(
                f"Stats updated for annotator {annotator_id}: "
                f"accuracy={stats['avg_accuracy']:.1f}%, rating={stats['rating']:.1f}"
            )

            return {
                "status": "success",
                "annotator_id": annotator_id,
                "stats": stats
            }

        finally:
            db.close()

    except ValueError as e:
        logger.error(f"Annotator {annotator_id} not found: {str(e)}")
        return {
            "status": "error",
            "annotator_id": annotator_id,
            "error": str(e)
        }

    except Exception as e:
        logger.error(
            f"Failed to update stats for annotator {annotator_id}: {str(e)}",
            exc_info=True
        )

        # Retry with exponential backoff
        raise self.retry(
            exc=e,
            countdown=600,  # Wait 10 minutes before retry
            max_retries=3
        )


@celery_app.task(bind=True, name="detect_and_handle_churn")
def detect_and_handle_churn(self: Task, inactive_days: int = 7, auto_reassign: bool = True):
    """
    Periodic task to detect inactive annotators and handle churn.

    Runs daily to:
    1. Detect annotators inactive for N days
    2. Optionally reassign their tasks automatically
    3. Log churn events for analytics

    Args:
        inactive_days: Days of inactivity threshold (default 7)
        auto_reassign: Automatically reassign tasks (default True)

    Returns:
        Dict with churn handling stats
    """
    logger.info(f"Detecting inactive annotators ({inactive_days}+ days)...")

    try:
        # Import here to avoid circular imports
        from app.db.session import SessionLocal
        from app.services.workforce import WorkforceManager

        # Create sync session for Celery
        db = SessionLocal()

        try:
            # Create async event loop
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)

            async def detect_and_reassign():
                """Async wrapper for churn detection and handling."""
                from app.db.session import AsyncSessionLocal

                async with AsyncSessionLocal() as async_db:
                    workforce_manager = WorkforceManager(async_db)

                    # Detect inactive annotators
                    inactive_list = await workforce_manager.detect_inactive_annotators(
                        inactive_days=inactive_days
                    )

                    if not auto_reassign:
                        return {
                            "inactive_count": len(inactive_list),
                            "reassigned_count": 0
                        }

                    # Reassign tasks from inactive annotators
                    reassigned_count = 0
                    failed_count = 0

                    for inactive in inactive_list:
                        if inactive['should_reassign']:
                            try:
                                from uuid import UUID
                                annotator_uuid = UUID(inactive['annotator_id'])
                                result = await workforce_manager.handle_annotator_churn(
                                    annotator_id=annotator_uuid,
                                    reason='inactive'
                                )
                                reassigned_count += result['tasks_reassigned']
                                logger.info(
                                    f"Reassigned {result['tasks_reassigned']} tasks "
                                    f"from inactive annotator {inactive['annotator_id']}"
                                )
                            except Exception as e:
                                failed_count += 1
                                logger.error(
                                    f"Failed to handle churn for {inactive['annotator_id']}: {str(e)}"
                                )

                    return {
                        "inactive_count": len(inactive_list),
                        "reassigned_count": reassigned_count,
                        "failed_count": failed_count
                    }

            # Run async task
            result = loop.run_until_complete(detect_and_reassign())
            loop.close()

            logger.info(
                f"Churn detection complete: {result['inactive_count']} inactive, "
                f"{result.get('reassigned_count', 0)} tasks reassigned"
            )

            return {
                "status": "success",
                "result": result
            }

        finally:
            db.close()

    except Exception as e:
        logger.error(f"Failed to detect/handle churn: {str(e)}", exc_info=True)

        # Retry with exponential backoff
        raise self.retry(
            exc=e,
            countdown=1800,  # Wait 30 minutes before retry
            max_retries=3
        )


@celery_app.task(bind=True, name="bulk_update_workforce_stats")
def bulk_update_workforce_stats(self: Task, period_days: int = 30):
    """
    Periodic task to bulk update all active annotator statistics.

    Runs daily to:
    1. Get all active annotators
    2. Update their performance stats
    3. Log any failures for monitoring

    Args:
        period_days: Period to calculate stats (default 30 days)

    Returns:
        Dict with bulk update stats
    """
    logger.info(f"Starting bulk workforce stats update (period={period_days} days)...")

    try:
        # Import here to avoid circular imports
        from app.db.session import SessionLocal
        from app.services.workforce import WorkforceManager
        from app.models.user import User, UserRole
        from sqlalchemy import select

        # Create sync session for Celery
        db = SessionLocal()

        try:
            # Create async event loop
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)

            async def bulk_update():
                """Async wrapper for bulk stats update."""
                from app.db.session import AsyncSessionLocal

                async with AsyncSessionLocal() as async_db:
                    workforce_manager = WorkforceManager(async_db)

                    # Get all active annotators
                    result = await async_db.execute(
                        select(User.id).where(
                            User.role.in_([UserRole.annotator, UserRole.reviewer]),
                            User.status == 'active'
                        )
                    )
                    annotator_ids = [row[0] for row in result.all()]

                    logger.info(f"Found {len(annotator_ids)} active annotators to update")

                    # Update stats for each annotator
                    updated_count = 0
                    failed_count = 0

                    for annotator_id in annotator_ids:
                        try:
                            await workforce_manager.update_annotator_stats(
                                annotator_id=annotator_id,
                                period_days=period_days
                            )
                            updated_count += 1
                        except Exception as e:
                            failed_count += 1
                            logger.error(
                                f"Failed to update stats for {annotator_id}: {str(e)}"
                            )

                    return {
                        "total_annotators": len(annotator_ids),
                        "updated_count": updated_count,
                        "failed_count": failed_count
                    }

            # Run async task
            result = loop.run_until_complete(bulk_update())
            loop.close()

            logger.info(
                f"Bulk stats update complete: {result['updated_count']}/{result['total_annotators']} "
                f"updated, {result['failed_count']} failed"
            )

            return {
                "status": "success",
                "result": result
            }

        finally:
            db.close()

    except Exception as e:
        logger.error(f"Failed to bulk update stats: {str(e)}", exc_info=True)

        # Retry with exponential backoff
        raise self.retry(
            exc=e,
            countdown=1800,  # Wait 30 minutes before retry
            max_retries=3
        )
