"""Celery application (used when TASK_QUEUE_MODE=celery)."""
from celery import Celery

from app.core.config import get_settings

settings = get_settings()

celery_app = Celery(
    "flowpilot",
    broker=settings.redis_url,
    backend=settings.redis_url,
    include=["app.workers.tasks"],
)
celery_app.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    task_acks_late=True,
    worker_prefetch_multiplier=1,
    beat_schedule={
        "mark-overdue-invoices": {
            "task": "app.workers.tasks.run_periodic_maintenance",
            "schedule": 3600.0,  # hourly
        },
        "run-automation-rules": {
            "task": "app.workers.tasks.run_automation_rules_all",
            "schedule": 1800.0,  # every 30 min
        },
    },
)
