"""
Celery background tasks for failure recovery system.

These tasks run periodically to detect and handle:
- Abandoned tasks
- SLA breaches
- Stale data cleanup
"""

from celery import Task
from app.workers.celery_app import celery_app
from app.db.session import SessionLocal
from app.services.failure_recovery import FailureRecoveryService


@celery_app.task(bind=True, name="check_abandoned_tasks")
def check_abandoned_tasks(self: Task, abandonment_threshold_hours: int = 24):
    """
    Detect and reassign tasks that have been stalled for too long.

    Runs every 1 hour.

    Args:
        abandonment_threshold_hours: Hours without update to consider abandoned (default: 24)
    """
    db = SessionLocal()
    try:
        # Create async session wrapper
        import asyncio

        async def run_abandonment_check():
            from app.db.session import async_session_maker
            async with async_session_maker() as async_db:
                recovery_service = FailureRecoveryService(async_db)
                result = await recovery_service.handle_task_abandonment(
                    abandonment_threshold_hours=abandonment_threshold_hours
                )
                return result

        # Run async function
        loop = asyncio.get_event_loop()
        if loop.is_running():
            # If loop is already running, create a new one
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)

        result = loop.run_until_complete(run_abandonment_check())

        return {
            "status": "success",
            "task": "check_abandoned_tasks",
            **result
        }

    except Exception as e:
        # Retry on failure with exponential backoff
        raise self.retry(
            exc=e,
            countdown=300,  # 5 minutes
            max_retries=3
        )
    finally:
        db.close()


@celery_app.task(bind=True, name="check_sla_breaches")
def check_sla_breaches(self: Task, warning_hours_before: int = 24):
    """
    Escalate tasks approaching or exceeding SLA deadlines.

    Runs every 15 minutes.

    Args:
        warning_hours_before: Hours before deadline to start warnings (default: 24)
    """
    db = SessionLocal()
    try:
        import asyncio

        async def run_sla_check():
            from app.db.session import async_session_maker
            async with async_session_maker() as async_db:
                recovery_service = FailureRecoveryService(async_db)
                result = await recovery_service.handle_sla_breach(
                    warning_hours_before=warning_hours_before
                )
                return result

        loop = asyncio.get_event_loop()
        if loop.is_running():
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)

        result = loop.run_until_complete(run_sla_check())

        return {
            "status": "success",
            "task": "check_sla_breaches",
            **result
        }

    except Exception as e:
        raise self.retry(
            exc=e,
            countdown=60,  # 1 minute (shorter retry for time-critical SLA checks)
            max_retries=5
        )
    finally:
        db.close()


@celery_app.task(bind=True, name="cleanup_stale_data")
def cleanup_stale_data(self: Task, days_threshold: int = 30):
    """
    Archive old dead letter tasks and cleanup stale drafts.

    Runs daily at 4 AM UTC.

    Args:
        days_threshold: Days of inactivity before archiving (default: 30)
    """
    db = SessionLocal()
    try:
        import asyncio

        async def run_cleanup():
            from app.db.session import async_session_maker
            async with async_session_maker() as async_db:
                recovery_service = FailureRecoveryService(async_db)
                result = await recovery_service.cleanup_stale_data(
                    days_threshold=days_threshold
                )
                return result

        loop = asyncio.get_event_loop()
        if loop.is_running():
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)

        result = loop.run_until_complete(run_cleanup())

        return {
            "status": "success",
            "task": "cleanup_stale_data",
            **result
        }

    except Exception as e:
        raise self.retry(
            exc=e,
            countdown=3600,  # 1 hour
            max_retries=3
        )
    finally:
        db.close()


@celery_app.task(bind=True, name="handle_quality_failure_task")
def handle_quality_failure_task(
    self: Task,
    task_id: str,
    failure_reason: str,
    qa_details: dict
):
    """
    Handle quality failure by creating rework task.

    This is typically triggered from the QA pipeline, not on a schedule.

    Args:
        task_id: UUID of the failed task
        failure_reason: Reason for quality failure
        qa_details: QA pipeline results
    """
    db = SessionLocal()
    try:
        import asyncio
        from uuid import UUID

        async def run_quality_failure():
            from app.db.session import async_session_maker
            async with async_session_maker() as async_db:
                recovery_service = FailureRecoveryService(async_db)
                rework_task = await recovery_service.handle_quality_failure(
                    task_id=UUID(task_id),
                    failure_reason=failure_reason,
                    qa_details=qa_details
                )
                return str(rework_task.id) if rework_task else None

        loop = asyncio.get_event_loop()
        if loop.is_running():
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)

        rework_task_id = loop.run_until_complete(run_quality_failure())

        return {
            "status": "success",
            "task": "handle_quality_failure",
            "original_task_id": task_id,
            "rework_task_id": rework_task_id
        }

    except Exception as e:
        raise self.retry(
            exc=e,
            countdown=300,  # 5 minutes
            max_retries=5
        )
    finally:
        db.close()
