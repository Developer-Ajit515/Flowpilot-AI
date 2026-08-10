"""Task queue abstraction.

TASK_QUEUE_MODE=celery -> tasks are dispatched to Celery workers (Redis
broker) — the production path (docker-compose runs a worker container).
TASK_QUEUE_MODE=eager  -> tasks run in a local background thread — used
for development on machines without Redis, and synchronously in tests.

Task functions themselves are queue-agnostic: they take plain arguments
and open their own database session.
"""
from __future__ import annotations

import threading

from app.core.config import get_settings
from app.core.logging import get_logger

logger = get_logger("queue")

_TEST_SYNC = False  # tests set this to run jobs inline


def set_test_sync(value: bool) -> None:
    global _TEST_SYNC
    _TEST_SYNC = value


def enqueue(task_name: str, *args) -> None:
    settings = get_settings()
    if settings.task_queue_mode == "celery" and not _TEST_SYNC:
        from app.workers.celery_app import celery_app

        celery_app.send_task(task_name, args=list(args))
        return

    from app.workers import tasks as task_module

    fn = getattr(task_module, task_name.rsplit(".", 1)[-1])
    if _TEST_SYNC:
        fn(*args)
        return

    thread = threading.Thread(target=_run_safely, args=(fn, args), daemon=True)
    thread.start()


def _run_safely(fn, args) -> None:
    try:
        fn(*args)
    except Exception:
        logger.exception("background_task_failed", task=getattr(fn, "__name__", str(fn)))
