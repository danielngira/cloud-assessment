from takeoff.api.schemas import build_job
from takeoff.core.errors import ProgressPublishError
from takeoff.core.retry import RetryPolicy
from takeoff.reporting import totals
from takeoff.scheduler import dispatcher
from takeoff.services import vision
from takeoff.storage import repo_jobs, repo_pages, repo_results
from takeoff.storage.db import Database
from takeoff.workers import render


def test_retry_after_progress_failure_stores_one_result(monkeypatch):
    monkeypatch.setattr(vision.random, "random", lambda: 1.0)
    events = []

    def publish(job_id, page_no, pages_done, total_pages):
        events.append(pages_done)
        if len(events) == 1:
            raise ProgressPublishError("injected failure after saving result")

    monkeypatch.setattr("takeoff.workers.progress.publish", publish)
    db = Database()
    job = build_job("retry", 1)
    repo_jobs.create(db, job)
    expected = vision.analyze_page(render.render_page(job, 1).data)["area_sqft"]
    policy = RetryPolicy(max_attempts=2, base_s=0, cap_s=0, jitter=False)
    assert dispatcher.run_page(db, job, 1, dispatcher.gate_for(job), policy)
    attempts = repo_pages.get(db, job.job_id, 1)["attempts"]
    rows = totals.measured_pages(db, job.job_id)
    total = totals.job_total(db, job.job_id)
    done = repo_jobs.get(db, job.job_id)["pages_done"]
    print(f"attempts={attempts} rows={rows} total={total:.2f} expected={expected:.2f} done={done} events={events}")
    assert (attempts, rows, total, done, events) == (2, 1, expected, 1, [1, 1])


def test_existing_page_result_rejects_a_new_receipt():
    db = Database()
    job = build_job("existing", 1)
    repo_jobs.create(db, job)
    assert repo_results.record(db, "old-invocation-receipt", job.job_id, 1, 10.0)
    stored = repo_results.record(db, "new-receipt", job.job_id, 1, 20.0)
    rows = totals.page_breakdown(db, job.job_id)
    print(f"second_insert={stored} stored_rows={rows}")
    assert stored is False
    assert rows == [(1, 10.0)]
