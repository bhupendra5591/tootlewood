"""Producer-only Celery client. The gateway enqueues jobs by task name
(architecture.md §2: "enqueues job" -> Redis -> orchestrator worker) without
importing the orchestrator's task code — that's the seam that keeps the two
services independently deployable."""

from celery import Celery

from settings import get_settings

RUN_PIPELINE_TASK_NAME = "orchestrator.run_pipeline"

_settings = get_settings()
celery_client = Celery(broker=_settings.redis_url, backend=_settings.redis_url)


def enqueue_pipeline_run(generation_id: str) -> None:
    celery_client.send_task(RUN_PIPELINE_TASK_NAME, args=[generation_id])
