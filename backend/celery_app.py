"""Celery application.

The FastAPI API imports this module only to *enqueue* jobs (via send_task by
name), so importing it must NOT pull in qlib. The worker, started with
``-A backend.celery_app``, imports the task module (``imports`` below) which does
pull in qlib — that's fine, the worker runs in the Linux image.

``worker_max_tasks_per_child=1``: qlib uses process-wide global state (qlib.init
sets a global config + data caches). Recycling the worker child after every task
guarantees each backtest runs in a clean process.
"""

from celery import Celery

from backend.config import get_settings

settings = get_settings()

celery_app = Celery(
    "backtest",
    broker=settings.redis_url,
    backend=settings.redis_url,
)

celery_app.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    task_track_started=True,
    timezone="UTC",
    worker_max_tasks_per_child=1,
    # The worker imports this so the @task is registered. Plain `import
    # celery_app` (the API path) does NOT execute this, so the API stays
    # qlib-free.
    imports=("backend.services.job_dispatcher",),
)
