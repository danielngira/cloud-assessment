# Job settlement with unreadable pages and progress outages

**Issue.** Both runners watched the measured-page count. A 97-page job with
96 measurements and one unreadable page waited for the timeout and became
`stuck`. The same count could also report `complete` while a measured page
was still pending during progress retries. With only the retry deduplication
fix applied, both runners still showed that mismatch in the persistent
publisher outage. The existing tests covered successful jobs and isolated
worker failures without checking settlement for a mixed-outcome job.

**Fix.** Both runners now settle when every page is `done` or `failed`.
The unreadable-page job completes with 96 measurements, one failed page,
and a partial total of 960.00 sq ft in the fixture. A persistent publisher
outage still gets four attempts. Once those attempts run out, the scheduler
logs the outage and retains the saved measurement as a completed page.

**Decisions and tradeoffs.** Keep the existing `complete` status and use
failed-page counts to identify partial totals. The progress topic can miss
an event during an outage and the job status remains available through the
API. Polling terminal page states adds a database read to each settlement
poll. A genuinely pending page can still time out.

[Experiment and command output](../experiments/README.md#04--job-settlement)
