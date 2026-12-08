from ..core import clock


def record(db, receipt, job_id, page_no, area_sqft, source="vision", *, count_done=False):
    """Store the first result for a page and optionally advance the job count."""
    with db.tx() as cur:
        cur.execute(
            "INSERT INTO results (receipt, job_id, page_no, area_sqft, source) "
            "SELECT ?, ?, ?, ?, ? WHERE NOT EXISTS ("
            "SELECT 1 FROM results WHERE job_id = ? AND page_no = ?) "
            "ON CONFLICT(receipt) DO NOTHING",
            (receipt, job_id, page_no, area_sqft, source, job_id, page_no),
        )
        stored = cur.rowcount == 1
        if stored and count_done:
            cur.execute(
                "UPDATE jobs SET pages_done = pages_done + 1, updated_at = ? WHERE job_id = ?",
                (clock.stamp(), job_id),
            )
        return stored


def rows(db, job_id):
    return db.query(
        "SELECT page_no, area_sqft FROM results WHERE job_id = ? ORDER BY page_no", (job_id,)
    )


def count(db, job_id):
    return db.query_one("SELECT COUNT(*) FROM results WHERE job_id = ?", (job_id,))[0]


def sum_area(db, job_id):
    return db.query_one(
        "SELECT COALESCE(SUM(area_sqft), 0) FROM results WHERE job_id = ?", (job_id,)
    )[0]
