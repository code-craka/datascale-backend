from celery import Celery
from celery.schedules import crontab
from app.config import settings

celery_app = Celery(
    "datascale_workers",
    broker=settings.CELERY_BROKER_URL,
    backend=settings.CELERY_RESULT_BACKEND
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    task_track_started=True,
    task_time_limit=3600,  # 1 hour
    task_soft_time_limit=3000,  # 50 minutes
)

# Celery Beat schedule for periodic tasks
celery_app.conf.beat_schedule = {
    # Task routing - every 10 seconds
    'process-task-queue-every-10-seconds': {
        'task': 'process_task_queue',
        'schedule': 10.0,  # Run every 10 seconds
    },
    # Workforce management - daily at 2 AM UTC
    'bulk-update-workforce-stats-daily': {
        'task': 'bulk_update_workforce_stats',
        'schedule': crontab(hour=2, minute=0),  # Run daily at 2 AM UTC
        'kwargs': {'period_days': 30}
    },
    # Churn detection - daily at 3 AM UTC
    'detect-and-handle-churn-daily': {
        'task': 'detect_and_handle_churn',
        'schedule': crontab(hour=3, minute=0),  # Run daily at 3 AM UTC
        'kwargs': {'inactive_days': 7, 'auto_reassign': True}
    },
    # Failure Recovery - check abandoned tasks every 1 hour
    'check-abandoned-tasks-hourly': {
        'task': 'check_abandoned_tasks',
        'schedule': crontab(minute=0),  # Run every hour at minute 0
        'kwargs': {'abandonment_threshold_hours': 24}
    },
    # Failure Recovery - check SLA breaches every 15 minutes
    'check-sla-breaches-15min': {
        'task': 'check_sla_breaches',
        'schedule': crontab(minute='*/15'),  # Run every 15 minutes
        'kwargs': {'warning_hours_before': 24}
    },
    # Failure Recovery - cleanup stale data daily at 4 AM UTC
    'cleanup-stale-data-daily': {
        'task': 'cleanup_stale_data',
        'schedule': crontab(hour=4, minute=0),  # Run daily at 4 AM UTC
        'kwargs': {'days_threshold': 30}
    },
}

# Auto-discover tasks
celery_app.autodiscover_tasks(['app.workers'])
