"""Request handlers.

No web framework: the deployed service is API Gateway in front of a Lambda
whose handler calls these functions with the decoded body, and the local
tests call them the same way.
"""

import threading
from weakref import WeakKeyDictionary

from ..cache.ttl import TTLCache
from ..config import flags, settings
from ..core.errors import NotFound, ValidationError
from ..reporting import totals
from ..scheduler import dispatcher, legacy_runner, orchestrator
from ..storage import repo_jobs
from ..util.logging import get_logger
from . import schemas, serializers

log = get_logger("api")

_status_caches = WeakKeyDictionary()
_runs = WeakKeyDictionary()
_state_lock = threading.Lock()


def _status_cache_for(db):
    with _state_lock:
        cache = _status_caches.get(db)
        if cache is None:
            cache = TTLCache(settings.cache.status_ttl_s)
            _status_caches[db] = cache
        return cache


def _run(db, job):
    if flags.LEGACY_RUNNER:
        legacy_runner.start_and_wait(db, job, create=False)
        return
    dispatcher.fan_out(db, job)
    orchestrator.wait(db, job.job_id)


def submit_job(db, payload):
    """POST /jobs"""
    req = schemas.parse_submit(payload)
    job = schemas.build_job(req.job_id, req.total_pages, req.scale, req.sheet_size)
    # Create the job and its pages before the response, and register the
    # local wait event before another request can observe the submission.
    with _state_lock:
        if not repo_jobs.create(db, job, if_absent=True):
            row = repo_jobs.get(db, job.job_id)
            if (row["total_pages"], row["scale"], row["sheet_size"]) != (
                job.total_pages, job.scale, job.sheet_size
            ):
                raise ValidationError("job_id already exists with different job parameters")
            return serializers.job_row(row)
        done = threading.Event()
        _runs.setdefault(db, {})[job.job_id] = done

    def target():
        try:
            _run(db, job)
        except Exception:  # pragma: no cover - surfaced via job status
            log.exception("job %s crashed", job.job_id)
        finally:
            done.set()

    threading.Thread(target=target, name="job-" + job.job_id, daemon=True).start()
    return serializers.job_row(repo_jobs.get(db, job.job_id))


def get_job(db, job_id):
    """GET /jobs/{job_id}"""
    cache = _status_cache_for(db)
    cached = cache.get(job_id)
    if cached is not None:
        return cached
    row = repo_jobs.get(db, job_id)
    body = serializers.job_row(row)
    cache.put(job_id, body)
    return body


def get_totals(db, job_id):
    """GET /jobs/{job_id}/totals"""
    row = repo_jobs.get(db, job_id)
    return serializers.totals_body(
        row, totals.job_total(db, job_id), totals.measured_pages(db, job_id)
    )


def wait(db, job_id, timeout_s=None):
    """Block until the job's run finishes. Test helper; the API itself never
    blocks."""
    with _state_lock:
        done = _runs.get(db, {}).get(job_id)
    if done is None:
        raise NotFound(job_id)
    if timeout_s is None:
        timeout_s = float(settings.scheduler.completion_timeout_s) + 5.0
    done.wait(timeout_s)
    _status_cache_for(db).invalidate(job_id)
    return get_job(db, job_id)
