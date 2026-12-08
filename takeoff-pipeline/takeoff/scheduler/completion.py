"""Completion.

The job row is the source of truth for the dashboard. A job settles when
every page has reached a terminal state; if that does not happen
within the completion timeout the job is marked stuck for the on-call to
look at.
"""

import time

from ..storage import repo_jobs, repo_pages


def is_settled(db, row):
    states = repo_pages.count_by_status(db, row["job_id"])
    return states.get("done", 0) + states.get("failed", 0) == row["total_pages"]


def wait_for_settle(db, job_id, timeout_s, poll_s):
    deadline = time.monotonic() + float(timeout_s)
    while time.monotonic() < deadline:
        row = repo_jobs.get(db, job_id)
        if is_settled(db, row):
            repo_jobs.set_status(db, job_id, "complete")
            return repo_jobs.get(db, job_id)
        time.sleep(float(poll_s))
    repo_jobs.set_status(db, job_id, "stuck")
    return repo_jobs.get(db, job_id)
