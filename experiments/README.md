# Part 1 experiments

Run the commands with Python 3 and pytest installed. The original run used a
temporary copy of the supplied pipeline captured before any edits. The local
Python lacked pytest, so the recorded runs loaded pytest 9.2.0 and its
dependencies from the existing uv cache via `PYTHONPATH`.

The `supplied-baseline` tag contains the saved starter pipeline. From the
submission repository root, make a separate checkout for the original-code
commands below:

```sh
export ASSESSMENT_ROOT="$PWD"
git worktree add --detach ../cloud-assessment-baseline supplied-baseline
cd ../cloud-assessment-baseline/takeoff-pipeline
```

Use `$ASSESSMENT_ROOT/takeoff-pipeline` for the fixed-code commands.

## Baseline

From the original pipeline directory, run:

```sh
PYTHONDONTWRITEBYTECODE=1 python3 -m pytest -p no:cacheprovider
```

All 28 tests passed. See [baseline output](outputs/00-baseline.txt).

## 01 — Measurements reused across drawing scales

Set `ASSESSMENT_ROOT` to the absolute path to this assessment directory.
From the original pipeline directory, run:

```sh
PYTHONDONTWRITEBYTECODE=1 python3 -m pytest -p no:cacheprovider -q -s "$ASSESSMENT_ROOT/experiments/test_measurement_memo.py"
```

From the fixed `takeoff-pipeline/` directory, run:

```sh
PYTHONDONTWRITEBYTECODE=1 python3 -m pytest -p no:cacheprovider -q -s ../experiments/test_measurement_memo.py tests
```

The original memo used a set fingerprint based on sheet size and page count,
plus the page number. Scale changes the rendered bytes seen by vision, so a
second job with a different scale could reuse stale measurements whenever
sheet size and page count matched and the prior entries were still warm. A
cold run measures the pages directly. This affects even small sets and can
shift every measured page in a larger set. Existing memo tests covered
expiration, retrieval, and key stability for identical uploads.

The fixed key includes the rendered scale and has a different shape from old
entries. The test suppresses simulated random vision timeouts to isolate memo
behavior and checks the actual job totals and per-page results.

| Observation | Original | Fixed |
| --- | ---: | ---: |
| Warm scale-96 total (sq ft) | 3,108.36 | 2,386.39 |
| Cold scale-96 total (sq ft) | 2,386.39 | 2,386.39 |
| Warm pages differing from cold reference | 12/12 | 0/12 |
| Same-scale reupload hits | 12/12 | 12/12 |

[Original output](outputs/01-memo-before.txt) · [Fixed output](outputs/01-memo-after.txt)

## 02 — Duplicated rendered sheets

With `ASSESSMENT_ROOT` set as above, run from the original pipeline directory:

```sh
PYTHONDONTWRITEBYTECODE=1 python3 -m pytest -p no:cacheprovider -q -s "$ASSESSMENT_ROOT/experiments/test_rendered_sheet_identity.py"
```

From the fixed `takeoff-pipeline/` directory, run:

```sh
PYTHONDONTWRITEBYTECODE=1 python3 -m pytest -p no:cacheprovider -q -s ../experiments tests
```

| Observation | Original | Fixed |
| --- | ---: | ---: |
| Distinct inputs across 495 renderable pages | 491 | 495 |
| Duplicate pairs | 4 | 0 |
| Page 100 area (sq ft) | 82.19 | 82.19 |
| Page 199 area (sq ft) | 82.19 | 339.70 |
| Deliberately corrupt pages rejected | 5 | 5 |
| Changed rendered input reused the memo key | Yes | No |

[Original output](outputs/02-render-before.txt) · [Fixed output](outputs/02-render-after.txt) · [Outcome note](../docs/02-sheet-rendering.md)

## 03 — Duplicate results after a page retry

With `ASSESSMENT_ROOT` set as above, run from the original pipeline directory:

```sh
PYTHONDONTWRITEBYTECODE=1 python3 -m pytest -p no:cacheprovider -q -s "$ASSESSMENT_ROOT/experiments/test_page_retry.py"
```

From the fixed `takeoff-pipeline/` directory, run:

```sh
PYTHONDONTWRITEBYTECODE=1 python3 -m pytest -p no:cacheprovider -q -s ../experiments tests
```

| Observation | Original | Fixed |
| --- | ---: | ---: |
| Invocation attempts | 2 | 2 |
| Stored rows | 2 | 1 |
| Completed-page count | 2 | 1 |
| Total (sq ft) | 382.60 | 191.30 |
| Progress counts passed to the publisher | 1, 2 | 1, 1 |
| Rows after writing a new receipt for a previously stored page | 2 | 1 |

[Original output](outputs/03-retry-before.txt) · [Fixed output](outputs/03-retry-after.txt) · [Outcome note](../docs/03-page-retry.md)

## 04 — Job settlement

With `ASSESSMENT_ROOT` set as above, run from the original pipeline directory:

```sh
PYTHONDONTWRITEBYTECODE=1 python3 -m pytest -p no:cacheprovider -q -s --tb=short "$ASSESSMENT_ROOT/experiments/test_job_settlement.py"
```

To isolate the settlement changes, copy the fixed pipeline and restore
`takeoff/scheduler/{completion,dispatcher,legacy_runner}.py` and
`takeoff/storage/repo_pages.py` from the original in that copy. Run the
same command from the copy. This retains retry deduplication.

From the fixed `takeoff-pipeline/` directory, run:

```sh
PYTHONDONTWRITEBYTECODE=1 python3 -m pytest -p no:cacheprovider -q -s ../experiments tests
```

| Observation | With deduplication alone | With settlement fix |
| --- | --- | --- |
| 97-page job, either runner | Stuck, 96 measured, 1 failed, 960.00 sq ft | Complete, 96 measured, 1 failed, 960.00 sq ft |
| Persistent publish outage, either runner | Complete observed while page was pending, 1 measured, 4 publishes attempted | Complete with page done, 1 measured, 0 failed, 4 publishes attempted |

The outage test injects a failure on every publish. The original outage
outcome varies with when the completion poll samples the counter. The
recorded run caught the default runner reporting complete before page
settlement and the legacy runner stuck after the counter overshot.

[Original output](outputs/04-settlement-before.txt) · [Deduplication only](outputs/04-settlement-after-dedup-only.txt) · [Fixed output](outputs/04-settlement-after.txt) · [Outcome note](../docs/04-job-settlement.md)

## 05 — Overlapping vision calls

With `ASSESSMENT_ROOT` set as above, run from the original pipeline directory:

```sh
PYTHONDONTWRITEBYTECODE=1 python3 -m pytest -p no:cacheprovider -q -s --tb=short "$ASSESSMENT_ROOT/experiments/test_vision_concurrency.py"
```

From the fixed `takeoff-pipeline/` directory, run:

```sh
PYTHONDONTWRITEBYTECODE=1 python3 -m pytest -p no:cacheprovider -q -s ../experiments tests
```

Each run launches two 30-page jobs at different scales with a cold memo.
The experiment injects 25 ms vision call latency, suppresses random
timeouts, and sets a 1.5 s job deadline. Original throttle counts vary with
thread scheduling. Peak concurrency was ten in every run because the
fixture refuses extra calls.

| Configuration | Original throttles | Fixed throttles |
| --- | ---: | ---: |
| Shipped default | 200 | 0 |
| Shared scheduling explicitly off | 120 | 0 |
| Legacy runner | 85 | 0 |
| Configured limit of 50 | 190 | 0 |

Both jobs measured all 30 pages in every fixed run.

[Original output](outputs/05-concurrency-before.txt) · [Fixed output](outputs/05-concurrency-after.txt) · [Outcome note](../docs/05-vision-concurrency.md)

## 06 — API inputs and reporting

With `ASSESSMENT_ROOT` set as above, run from the original pipeline directory:

```sh
PYTHONDONTWRITEBYTECODE=1 python3 -m pytest -p no:cacheprovider -q -s --tb=short "$ASSESSMENT_ROOT/experiments/test_api_reporting.py"
```

From the fixed `takeoff-pipeline/` directory, run:

```sh
PYTHONDONTWRITEBYTECODE=1 python3 -m pytest -p no:cacheprovider -q -s ../experiments tests
```

The original run had five failing checks and two passing controls.
The fixed suite had 49 passes, including all seven API checks.

[Original output](outputs/06-api-before.txt) · [Fixed output](outputs/06-api-after.txt) · [Outcome note](../docs/06-api-reporting.md)

## 07 — API job identity

With `ASSESSMENT_ROOT` set as above, run from the original pipeline directory:

```sh
PYTHONDONTWRITEBYTECODE=1 python3 -m pytest -p no:cacheprovider -q -s --tb=short "$ASSESSMENT_ROOT/experiments/test_api_job_identity.py"
```

From the fixed `takeoff-pipeline/` directory, run:

```sh
PYTHONDONTWRITEBYTECODE=1 python3 -m pytest -p no:cacheprovider -q -s ../experiments tests
```

The concurrent test forces both original existence checks to finish before
either insert and uses two connections to the same SQLite file. The
experiment replaces the background runner with a counter to isolate API
submission. The fixed path uses an atomic insert and has no pre-insert
existence check.

| Observation | Original | Fixed |
| --- | --- | --- |
| Identical concurrent requests accepted | 1 of 2 | 2 of 2 |
| Runs started | 1 | 1 |
| Page rows from the two-page request | 2 | 2 |
| Same ID, submitted scale 96 after scale 48 | Returned scale 48 | Validation error |
| Status read in a second database with scale 96 | Returned scale 48 | Returned scale 96 |
| Empty database read with same cached ID | Returned the cached job | Job absent |

[Original output](outputs/07-job-identity-before.txt) · [Fixed output](outputs/07-job-identity-after.txt) · [Outcome note](../docs/07-api-job-identity.md)

## 08 — Final Part 1 verification

Set `ASSESSMENT_ROOT` to the directory containing this file's parent
`experiments/`. From the original pipeline directory, run:

```sh
cmp takeoff/services/vision.py "$ASSESSMENT_ROOT/takeoff-pipeline/takeoff/services/vision.py"
PYTHONDONTWRITEBYTECODE=1 python3 -m pytest -p no:cacheprovider -q \
  tests/test_storage.py::test_increment_done_is_exact_under_contention \
  tests/test_scheduler.py::test_backoff_grows_and_is_capped \
  tests/test_scheduler.py::test_permanent_errors_are_not_retried \
  tests/test_cache.py::test_ttl_cache_expires \
  tests/test_totals.py
```

From the fixed `takeoff-pipeline/` directory, run:

```sh
PYTHONDONTWRITEBYTECODE=1 python3 -m scripts.run_job --pages 120 --scale 48 --job-id verification-120
PYTHONDONTWRITEBYTECODE=1 python3 -m pytest -p no:cacheprovider -q ../experiments tests
```

[Verification output](outputs/08-part-one-verification.txt) · [Part 1 report](../docs/PART-1-REPORT.md)

## 09 — Cloud preflight and local checks

From the assessment root, run:

```sh
terraform -chdir=cloud fmt -check -no-color
terraform -chdir=cloud init -input=false -no-color
terraform -chdir=cloud validate -no-color
aws sts get-caller-identity --region us-east-2 --no-cli-pager
PYTHONDONTWRITEBYTECODE=1 python3 experiments/check_cloud_local.py
```

[Preflight output](outputs/09-cloud-preflight.txt) · [Local test doubles](outputs/09-cloud-local.txt) · [Cloud proof and live commands](../cloud/CLOUD-PROOF.md)
