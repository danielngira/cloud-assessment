# Shared vision concurrency limit

**Issue.** The shipped file sets `vision.shared_gate=true`, but the application
looked under `flags` and used the false default. The default runner then used
one gate per job, and the legacy runner used a separate semaphore per job.
Over a pair of overlapping 30-page jobs with cold caches and 25 ms simulated
vision latency, the original default path recorded 200 throttles and both
jobs lost measurements. The legacy path recorded 85 throttles. One quiet job
or a warm memo may never create enough overlapping calls to hit the limit.
The existing tests checked gate identity and permit counting in isolation.

**Fix.** Read the shipped setting and preserve explicit flag overrides.
Both runners use the same process-wide vision gate, enforced immediately
around the dependency call. Turning shared scheduling off retains the
per-job gate in addition to the account gate. Configuration can lower the
account gate's capacity, and values above ten are capped at the service
limit. In all four tested configurations, both jobs measured all 30 pages,
with peak concurrency of ten and zero throttles.

**Tradeoffs.** Excess work waits for a permit, so a busy process can still
have slower jobs. The elapsed times here reflect an injected latency and a
shortened completion deadline. They do not estimate customer latency.

## Applying the fix across AWS environments

For the ten-call account quota, route all measuring calls from all jobs
and environments through a shared admission mechanism keyed by the vision
account. One option is a centralized worker service with a global pool of
ten permits and sole access to the vision endpoint. With independent Lambda
workers, a shared DynamoDB permit table can conditionally acquire one of
ten slots using owner tokens. Release only the caller's slot after the
request finishes. Reclaim expired slots only after the maximum possible
remote call lifetime, including cases where the caller timed out but vision
is still processing. Back off on contention and monitor permit wait time,
429s, and expired permits. A Step Functions Map limit controls a single
execution's fan-out.

The in-memory gate and memo cannot coordinate separate Lambda invocations.
Use shared admission and a persistent, content-keyed memo. Replace the local
SQLite transaction with a DynamoDB conditional write keyed by job and page,
and use a transaction if writing a job counter alongside the result. Track
terminal state durably and keep notification delivery independent of the
stored result, for example through an outbox with retries.

[Experiment and command output](../experiments/README.md#05--overlapping-vision-calls)
