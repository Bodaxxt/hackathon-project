from datetime import UTC, datetime, timedelta

import pytest

from worker.beat_schedule import BEAT_SCHEDULE, cutoff_timestamps
from worker.tasks import weather as weather_tasks


def test_beat_schedule_contains_required_tasks() -> None:
    """Beat schedule defines 3h ingest, daily cleanup, and 15m provider health check."""
    assert "ingest-all-farms-every-3-hours" in BEAT_SCHEDULE
    assert "cleanup-old-snapshots-daily" in BEAT_SCHEDULE
    assert "provider-health-check-every-15-min" in BEAT_SCHEDULE


def test_cleanup_cutoff_timestamps() -> None:
    """Cleanup retains valid snapshots for 30 days and invalid snapshots for 7 days."""
    now = datetime(2026, 12, 12, 3, 0, tzinfo=UTC)
    valid_cutoff, invalid_cutoff = cutoff_timestamps(days=30, now=now)
    assert valid_cutoff == now - timedelta(days=30)
    assert invalid_cutoff == now - timedelta(days=7)


def test_ingest_single_farm_task_retries_on_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """ingest_single_farm_task invokes Celery retry when execution raises."""

    async def _boom(_farm_id: str) -> dict[str, object]:
        raise RuntimeError("db unavailable")

    monkeypatch.setattr(weather_tasks, "_run_ingest_single", _boom)

    retry_called: dict[str, object] = {}

    def _fake_retry(*, exc: Exception, countdown: int) -> None:
        retry_called["exc"] = exc
        retry_called["countdown"] = countdown
        raise RuntimeError("retried")

    monkeypatch.setattr(weather_tasks.ingest_single_farm_task, "retry", _fake_retry)

    with pytest.raises(RuntimeError, match="retried"):
        weather_tasks.ingest_single_farm_task.run("00000000-0000-4000-8000-000000000001")

    assert retry_called["countdown"] == 30


def test_cleanup_task_invokes_async_runner(monkeypatch: pytest.MonkeyPatch) -> None:
    """cleanup_old_snapshots_task delegates to _run_cleanup_snapshots and returns count."""

    async def _fake_cleanup(days: int = 30) -> int:
        assert days == 30
        return 14

    monkeypatch.setattr(weather_tasks, "_run_cleanup_snapshots", _fake_cleanup)
    assert weather_tasks.cleanup_old_snapshots_task.run(days=30) == 14
