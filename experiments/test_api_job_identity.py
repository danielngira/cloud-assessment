import threading
from concurrent.futures import ThreadPoolExecutor

import pytest

from takeoff.api import app
from takeoff.api.schemas import build_job
from takeoff.core.errors import NotFound, ValidationError
from takeoff.storage import repo_jobs
from takeoff.storage.db import Database


def test_concurrent_replays_start_one_job(monkeypatch, tmp_path):
    db_file = str(tmp_path / "jobs.sqlite")
    databases = [Database(db_file), Database(db_file)]
    launch = threading.Barrier(2)
    checked = threading.Barrier(2)
    ran = threading.Event()
    runs = []
    exists = repo_jobs.exists

    def synchronized_exists(db, job_id):
        present = exists(db, job_id)
        checked.wait(timeout=2)
        return present

    def record_run(db, job):
        runs.append(job.job_id)
        ran.set()

    def submit(db):
        launch.wait(timeout=2)
        try:
            return app.submit_job(db, {"job_id": "concurrent-replay", "total_pages": 2})["job_id"]
        except Exception as exc:
            return type(exc).__name__

    monkeypatch.setattr(repo_jobs, "exists", synchronized_exists)
    monkeypatch.setattr(app, "_run", record_run)
    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = list(pool.map(submit, databases))
    assert ran.wait(2)
    page_count = databases[0].query_one("SELECT COUNT(*) FROM pages")[0]
    print(f"successful_submissions={responses.count('concurrent-replay')}/2 responses={responses} runs={len(runs)} pages={page_count}")
    assert responses == ["concurrent-replay"] * 2
    assert (len(runs), page_count) == (1, 2)


def test_changed_payload_for_existing_job_is_rejected(monkeypatch):
    monkeypatch.setattr(app, "_run", lambda *args: None)
    db = Database()
    request = {"job_id": "changed-replay", "total_pages": 3, "scale": 48}
    original = app.submit_job(db, request)
    assert app.submit_job(db, dict(request, scale="48.0")) == original
    with pytest.raises(ValidationError):
        try:
            response = app.submit_job(db, dict(request, scale=96))
        except ValidationError:
            print("submitted_scale=96 rejected=True")
            raise
        print(f"submitted_scale=96 rejected=False returned_scale={response['scale']}")


def test_status_and_wait_are_scoped_to_the_database(monkeypatch):
    first, second, empty = (Database() for _ in range(3))
    job_id = "same-id"
    repo_jobs.create(first, build_job(job_id, 2, scale=48))
    repo_jobs.create(second, build_job(job_id, 3, scale=96))
    first_status = app.get_job(first, job_id)
    second_status = app.get_job(second, job_id)
    try:
        app.get_job(empty, job_id)
    except NotFound:
        missing = True
    else:
        missing = False

    monkeypatch.setattr(app, "_run", lambda *args: None)
    app.submit_job(first, {"job_id": "only-in-first", "total_pages": 1})
    app.wait(first, "only-in-first")
    try:
        app.wait(empty, "only-in-first")
    except NotFound:
        wait_isolated = True
    else:
        wait_isolated = False
    print(f"first_scale={first_status['scale']} second_scale={second_status['scale']} empty_not_found={missing} wait_not_found={wait_isolated}")
    assert (first_status["scale"], second_status["scale"], missing, wait_isolated) == (48, 96, True, True)
