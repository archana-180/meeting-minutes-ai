import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from workers.celery_app import celery_app


@celery_app.task(name="workers.tasks.process_meeting")
def process_meeting(meeting_id: int, job_id: int) -> str:
    # Imported lazily: the heavy AI libraries are only loaded inside the worker process.
    from ai_engine.pipeline import run_pipeline

    run_pipeline(meeting_id, job_id)
    return "done"