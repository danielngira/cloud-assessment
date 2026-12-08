# Duplicate measurements on page retries

**Issue.** A progress publish failure occurred after the result and counter
were saved. A retry had a fresh invocation ID, so it also had a fresh result
receipt. In the forced failure experiment, one page produced two rows, a
completed-page count of two, and 382.60 sq ft instead of 191.30 sq ft.
Larger jobs have more opportunities for a transient failure after saving.
The existing test checked duplicate receipts in isolation and the worker
test explicitly expected different receipts for two attempts at the same page.
That expectation has been corrected.

**Fix.** Key results by job and page, preserve the first stored measurement
even if it has an old receipt, and commit the worker's result and counter
increment together. The retry still publishes progress. Two attempts now
produce one row, one completed page, and 191.30 sq ft.

**Tradeoffs.** Invocation IDs remain available for tracing. The write guard
protects existing rows from another insert. Historical duplicates already in
storage require reconciliation or reruns before their totals can be trusted.
The experiment forced one publish failure followed by success. Persistent
publish failure and job settlement are separate cases to investigate.

[Experiment and command output](../experiments/README.md#03--duplicate-results-after-a-page-retry)
