from celery import Celery

from backend.config import settings

celery_app = Celery("meeting_minutes", broker=settings.REDIS_URL, backend=settings.REDIS_URL, include=["workers.tasks"])
celery_app.conf.update(
    task_track_started=True,
    worker_prefetch_multiplier=1,          # one heavy job at a time per worker
    broker_connection_retry_on_startup=True,
    broker_transport_options={"visibility_timeout": 60 * 60 * 24},  # long jobs must not be re-delivered
    result_expires=3600,
)
