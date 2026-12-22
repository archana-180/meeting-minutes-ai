"""Thin wrapper around Celery so the API never imports the heavy AI code."""
from workers.celery_app import celery_app


def enqueue_processing(meeting_id: int, job_id: int) -> str:
    result = celery_app.send_task("workers.tasks.process_meeting", args=[meeting_id, job_id])
    return result.id
