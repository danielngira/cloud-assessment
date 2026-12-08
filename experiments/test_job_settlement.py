import threading

import pytest

from takeoff.api import app
from takeoff.config import flags, settings
from takeoff.core.errors import ProgressPublishError
from takeoff.core.models import Measurement
from takeoff.storage import repo_pages
from takeoff.storage.db import Database


@pytest.fixture
def fast_job(monkeypatch):
    monkeypatch.setitem(settings._data["scheduler"], "completion_timeout_s", 0.4)
    monkeypatch.setitem(settings._data["scheduler"], "poll_interval_s", 0.005)
    monkeypatch.setattr("takeoff.workers.page_worker.vision_client.analyze", lambda *args: Measurement(10))
    return Database()


@pytest.mark.parametrize("legacy", [False, True])
def test_unreadable_page_settles_with_partial_total(fast_job, monkeypatch, legacy):
    monkeypatch.setattr(flags, "LEGACY_RUNNER", legacy)
    monkeypatch.setattr("takeoff.workers.progress.publish", lambda *args: None)
    job_id = f"unreadable-{legacy}"
    app.submit_job(fast_job, {"job_id": job_id, "total_pages": 97})
    status = app.wait(fast_job, job_id)
    totals = app.get_totals(fast_job, job_id)
    observed = (status["status"], totals["measured_pages"], totals["failed_pages"], totals["total"])
    print(f"legacy={legacy} status, measured, failed, total={observed}")
    assert observed == ("complete", 96, 1, 960.0)


@pytest.mark.parametrize("legacy", [False, True])
def test_persistent_progress_failure_preserves_measurement(fast_job, monkeypatch, legacy):
    monkeypatch.setattr(flags, "LEGACY_RUNNER", legacy)
    attempts = []
    publisher_finished = threading.Event()

    def publish(*args):
        attempts.append(1)
        if len(attempts) == 4:
            publisher_finished.set()
        raise ProgressPublishError("injected persistent outage")

    monkeypatch.setattr("takeoff.workers.progress.publish", publish)
    job_id = f"progress-outage-{legacy}"
    app.submit_job(fast_job, {"job_id": job_id, "total_pages": 1})
    status = app.wait(fast_job, job_id)
    assert publisher_finished.wait(1)
    totals = app.get_totals(fast_job, job_id)
    page = repo_pages.get(fast_job, job_id, 1)
    observed = (status["status"], totals["measured_pages"], totals["failed_pages"], page["status"])
    print(f"legacy={legacy} status, measured, failed, page={observed}; publishes={len(attempts)}")
    assert observed == ("complete", 1, 0, "done")
