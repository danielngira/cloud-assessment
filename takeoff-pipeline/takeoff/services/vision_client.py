"""Thin client over the vision service: gates concurrency, maps the
service's failure modes onto the pipeline's exception hierarchy, records
metrics."""

from contextlib import nullcontext

from ..config import settings
from ..core.errors import VisionUnavailable
from ..core.models import Measurement
from . import limiter, metrics, vision


def account_gate():
    capacity = min(int(settings.vision.max_in_flight), vision.MAX_CONCURRENT)
    return limiter.shared("vision", capacity)


def analyze(page, gate):
    """Measure one rendered page within the account and optional job limits."""
    shared_gate = account_gate()
    job_gate = gate if gate is not None and gate is not shared_gate else nullcontext()
    with metrics.timer("vision.analyze"):
        try:
            with job_gate, shared_gate:
                raw = vision.analyze_page(page.data)
        except vision.Throttled as exc:
            metrics.incr("vision.throttled")
            raise VisionUnavailable("throttled: {}".format(exc)) from exc
        except TimeoutError as exc:
            metrics.incr("vision.timeout")
            raise VisionUnavailable("timeout: {}".format(exc)) from exc
    metrics.incr("vision.ok")
    return Measurement(area_sqft=float(raw["area_sqft"]), source="vision")
