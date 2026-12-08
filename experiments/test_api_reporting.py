from datetime import datetime, timedelta, timezone

import pytest

from takeoff.api import app
from takeoff.api.schemas import build_job, parse_submit
from takeoff.cache import memo
from takeoff.config import settings
from takeoff.core import clock
from takeoff.core.errors import ValidationError
from takeoff.core.models import Measurement
from takeoff.storage import repo_jobs
from takeoff.storage.db import Database


@pytest.mark.parametrize("field, value", [("scale", "48.9"), ("total_pages", 2.9), ("scale", "inf")])
def test_submit_rejects_fractional_or_nonfinite_input(field, value, monkeypatch):
    monkeypatch.setattr(app, "_run", lambda *args: None)
    payload = {"total_pages": 3, "scale": 48, field: value}
    with pytest.raises(ValidationError):
        app.submit_job(Database(), payload)
    print(f"rejected {field}={value!r}")


def test_submit_accepts_integral_numeric_strings():
    request = parse_submit({"total_pages": "3.0", "scale": "4.8e1"})
    assert (request.total_pages, request.scale) == (3, 48)


def test_new_and_legacy_timestamps_are_reported_as_utc(monkeypatch):
    fixed_utc = datetime(2026, 1, 15, 18, tzinfo=timezone.utc)
    region = timezone(timedelta(hours=-6))
    monkeypatch.setattr(clock, "REGION_TZ", region)
    monkeypatch.setattr(clock, "utc_now", lambda: fixed_utc)
    monkeypatch.setattr(clock, "wall_now", lambda: datetime(2026, 1, 15, 12))
    db = Database()
    repo_jobs.create(db, build_job("new-timestamp", 1))
    repo_jobs.create(db, build_job("legacy-timestamp", 1))
    db.execute("UPDATE jobs SET created_at = ? WHERE job_id = ?", ("2026-01-15T12:00:00", "legacy-timestamp"))
    new = app.get_job(db, "new-timestamp")["created_at"]
    legacy = app.get_job(db, "legacy-timestamp")["created_at"]
    print(f"new={new} legacy={legacy} expected=2026-01-15T18:00:00Z")
    assert new == legacy == "2026-01-15T18:00:00Z"


def test_terminal_progress_includes_failed_pages():
    db = Database()
    job = build_job("partial-progress", 97)
    repo_jobs.create(db, job)
    db.execute("UPDATE jobs SET status='complete', pages_done=96, pages_failed=1 WHERE job_id=?", (job.job_id,))
    status = app.get_job(db, job.job_id)
    print(f"status={status['status']} progress_pct={status['progress_pct']} failed_pages={status['pages_failed']}")
    assert status["progress_pct"] == 100.0


def test_totals_convert_units_and_round_after_summing(monkeypatch):
    memo.clear()
    monkeypatch.setitem(settings._data["display"], "units", "sqm")
    monkeypatch.setitem(settings._data["display"], "decimals", 2)
    monkeypatch.setattr("takeoff.workers.page_worker.vision_client.analyze", lambda *args: Measurement(10.25))
    monkeypatch.setattr("takeoff.workers.progress.publish", lambda *args: None)
    db = Database()
    job_id = "unit-control"
    app.submit_job(db, {"job_id": job_id, "total_pages": 3})
    app.wait(db, job_id)
    result = app.get_totals(db, job_id)
    print(f"sum=30.75 sqft reported={result['total']} {result['units']}")
    assert (result["total"], result["units"], result["measured_pages"]) == (2.86, "sqm", 3)
