from takeoff.cache import memo
from takeoff.reporting import totals
from takeoff.scheduler.orchestrator import run_job
from takeoff.services import vision
from takeoff.storage.db import Database


def test_warm_memo_preserves_measurements_at_a_different_scale(monkeypatch):
    monkeypatch.setattr(vision.random, "random", lambda: 1.0)
    memo.clear()
    db = Database()

    def measure(job_id, scale):
        assert run_job(db, job_id, 12, scale=scale)["status"] == "complete"
        rows = totals.page_breakdown(db, job_id)
        assert len(rows) == 12
        return rows, totals.job_total(db, job_id)

    _, original_total = measure("scale-48", 48)
    warm_rows, warm_total = measure("scale-96-warm", 96)
    hits_before_reupload = memo.stats()["hits"]
    repeated_rows, _ = measure("scale-96-repeat", 96)
    repeated_hits = memo.stats()["hits"] - hits_before_reupload
    memo.clear()
    cold_rows, cold_total = measure("scale-96-cold", 96)
    mismatches = sum(warm != cold for warm, cold in zip(warm_rows, cold_rows))
    print(
        f"scale_48={original_total:.2f} scale_96_warm={warm_total:.2f} "
        f"scale_96_cold={cold_total:.2f} mismatched_pages={mismatches}/12 "
        f"same_scale_reupload_hits={repeated_hits}/12"
    )
    assert warm_rows == cold_rows
    assert repeated_rows == cold_rows
    assert repeated_hits == 12
