from collections import defaultdict
from dataclasses import replace

import pytest

from takeoff.api.schemas import build_job
from takeoff.cache import memo
from takeoff.services import vision
from takeoff.workers import render


def test_rendered_sheets_are_distinct_at_maximum_set_size(monkeypatch):
    monkeypatch.setattr(vision.random, "random", lambda: 1.0)
    job = build_job("large-set", 500)
    pages_by_bytes = defaultdict(list)
    corrupt = []
    areas = {}

    for page_no in range(1, job.total_pages + 1):
        if page_no % 97 == 0:
            with pytest.raises(render.RenderError):
                render.render_page(job, page_no)
            corrupt.append(page_no)
            continue
        page = render.render_page(job, page_no)
        pages_by_bytes[page.data].append(page_no)
        if page_no in (100, 199):
            areas[page_no] = vision.analyze_page(page.data)["area_sqft"]

    collisions = [pages for pages in pages_by_bytes.values() if len(pages) > 1]
    labels = {n: render.sheet_label(n) for n in (1, 99, 100, 150, 199, 200, 500)}
    print(
        f"unique_rendered_inputs={len(pages_by_bytes)}/495 "
        f"collisions={collisions} corrupt={corrupt} areas={areas} labels={labels}"
    )
    assert not collisions
    assert labels == {
        1: "A-01", 99: "A-99", 100: "B-01", 150: "B-51",
        199: "B-100", 200: "C-01", 500: "F-01",
    }


def test_memo_tracks_rendered_input():
    job = build_job("revised-sheet", 200)
    page = render.render_page(job, 199)
    revised = replace(page, data=page.data + b"|revision")
    keys_match = memo.key_for(job, page) == memo.key_for(job, revised)
    print(f"changed_rendered_input_reuses_memo_key={keys_match}")
    assert not keys_match
