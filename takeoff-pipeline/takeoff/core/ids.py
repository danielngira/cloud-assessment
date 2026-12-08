import hashlib
import uuid


def new_job_id():
    return "job-" + uuid.uuid4().hex[:12]


def new_invocation_id():
    """Per-invocation identifier. In production this is the Lambda request
    id, which is what CloudWatch shows against every log line."""
    return uuid.uuid4().hex


def receipt(job_id, page_no):
    """Stable receipt for one stored page result across invocations."""
    raw = "/".join((str(job_id), str(page_no)))
    return hashlib.blake2b(raw.encode("utf-8"), digest_size=12).hexdigest()
