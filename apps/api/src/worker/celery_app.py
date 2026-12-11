from celery import Celery

from core.config import get_settings
from worker.beat_schedule import BEAT_SCHEDULE

settings = get_settings()

celery_app = Celery(
    "swdias",
    broker=settings.redis_url,
    backend=settings.redis_url,
    include=["worker.tasks.weather", "worker.tasks.decision"],
)

celery_app.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    timezone="UTC",
    enable_utc=True,
    task_acks_late=True,
    worker_prefetch_multiplier=1,
    beat_schedule=BEAT_SCHEDULE,
)
