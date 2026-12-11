from datetime import UTC, datetime, timedelta

from celery.schedules import crontab

BEAT_SCHEDULE: dict[str, dict[str, object]] = {
    "ingest-all-farms-every-3-hours": {
        "task": "worker.tasks.weather.ingest_all_farms_task",
        "schedule": crontab(minute=0, hour="*/3"),
    },
    "cleanup-old-snapshots-daily": {
        "task": "worker.tasks.weather.cleanup_old_snapshots_task",
        "schedule": crontab(minute=0, hour=3),
        "kwargs": {"days": 30},
    },
    "provider-health-check-every-15-min": {
        "task": "worker.tasks.weather.provider_health_check_task",
        "schedule": crontab(minute="*/15"),
    },
    "generate-daily-advisories-0500-utc": {
        "task": "worker.tasks.decision.generate_daily_advisories_task",
        "schedule": crontab(minute=0, hour=5),
    },
}


def cutoff_timestamps(days: int = 30, now: datetime | None = None) -> tuple[datetime, datetime]:
    """Return (valid_cutoff, invalid_cutoff) UTC timestamps for snapshot cleanup."""
    ref = now or datetime.now(tz=UTC)
    return ref - timedelta(days=days), ref - timedelta(days=7)
