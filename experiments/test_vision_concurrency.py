import time

import pytest

from takeoff.api import app
from takeoff.cache import memo
from takeoff.config import flags, settings
from takeoff.services import limiter, metrics, vision
from takeoff.storage.db import Database


def test_shipped_settings_enable_shared_gate():
    print(f"vision.shared_gate={settings.vision.shared_gate} effective={flags.SHARED_GATE}")
    assert settings.vision.shared_gate is True
    assert flags.SHARED_GATE is True


@pytest.mark.parametrize(
    "legacy, shared_override, configured_limit",
    [(False, None, 10), (False, False, 10), (True, None, 10), (False, True, 50)],
)
def test_overlapping_jobs_respect_vision_account_limit(
    monkeypatch, legacy, shared_override, configured_limit
):
    monkeypatch.setattr(flags, "LEGACY_RUNNER", legacy)
    if shared_override is not None:
        monkeypatch.setattr(flags, "SHARED_GATE", shared_override)
    monkeypatch.setitem(settings._data["vision"], "max_in_flight", configured_limit)
    monkeypatch.setitem(settings._data["scheduler"], "completion_timeout_s", 1.5)
    monkeypatch.setattr(vision.random, "uniform", lambda *args: 0.025)
    monkeypatch.setattr(vision.random, "random", lambda: 1.0)
    memo.clear()
    metrics.reset()
    limiter.reset_registry()
    vision.SERVICE.reset_counters()

    db = Database()
    job_ids = [f"concurrent-{legacy}-{shared_override}-{scale}" for scale in (48, 96)]
    started = time.monotonic()
    for job_id, scale in zip(job_ids, (48, 96)):
        app.submit_job(db, {"job_id": job_id, "total_pages": 30, "scale": scale})
    jobs = [app.wait(db, job_id) for job_id in job_ids]
    elapsed = time.monotonic() - started
    results = [(job["status"], job["pages_done"], job["pages_failed"]) for job in jobs]
    print(
        f"legacy={legacy} shared={flags.SHARED_GATE} configured_limit={configured_limit} "
        f"peak={vision.SERVICE.peak_in_flight} throttles={vision.SERVICE.throttled_count} "
        f"dispatcher_retries={metrics.counter('page.retry')} jobs={results} elapsed_s={elapsed:.3f}"
    )
    assert vision.SERVICE.peak_in_flight == 10
    assert vision.SERVICE.throttled_count == 0
    assert results == [("complete", 30, 0)] * 2
