# Part 1 investigation report

The local reproduction showed three ways a finished total could contain wrong
measurements: reusing another scale's cached result, rendering different
sheets as the same vision input, and counting a retried page twice. Two
separate mechanisms explained slow or stuck jobs: competing for the shared
vision quota and waiting for an unreadable page to count as measured. The
customer report supplied no job IDs, so the experiments establish mechanisms
and exposure conditions. They cannot identify which customer jobs were affected.

## Findings ranked by customer impact

The ranking prioritizes silently incorrect takeoff totals, then missed
measurements and delays, then API and reporting issues. See the linked
experiments for the failing tests, exact commands, and raw output.

1. **Wrong-scale memo reuse.** The key omitted scale, although scale changes
   the vision input. Jobs with the same sheet size and page count were exposed
   if an upload at another scale had populated the memo within its lifetime.
   A whole set could be affected even when every page appeared processed.
   The warm 12-page run changed from **3,108.36 to 2,386.39 sq ft**, matching the
   cold result on all 12 pages. The key now includes the digest of the
   rendered input and preserves 12/12 hits on an identical reupload. The
   starter cache tests exercised expiration and identical inputs, so they
   missed the collision between scales. [Memo outcome](01-measurement-memo.md)
2. **Duplicate results on retry.** A progress failure happened after saving the
   page. A fresh invocation ID generated a fresh receipt on the next attempt.
   More pages mean more opportunities for this failure, and the resulting
   extra row inflated both area and progress. A two-attempt reproduction went
   from **two rows and 382.60 sq ft to one row and 191.30 sq ft**. The worker
   uses job and page for result identity and commits the insert and counter
   together. The starter test explicitly required a new receipt per
   invocation and has been corrected. Its storage counterpart only retried
   the same receipt. [Retry outcome](03-page-retry.md)
3. **Duplicate drawing inputs in large sets.** The renderer advanced letters
   every 100 pages and wrapped numbers every 99. The first duplicate pair is
   at pages 100 and 199, so smaller jobs avoid that collision. The
   500-page fixture went from **491 to 495 distinct inputs** for 495 readable
   pages. Page 199 changed from **82.19 to 339.70 sq ft**. Numbering uses a
   single division and preserves the documented A-01 and B-51 examples.
   The starter renderer test only checked repeated rendering of one page.
   [Rendering outcome](02-sheet-rendering.md)
4. **Vision quota contention.** The shipped shared-gate setting was ignored
   by the dispatcher, and the legacy runner also used per-job concurrency.
   The hosted dependency caps accepted requests at ten across callers.
   Cold-cache jobs with overlapping vision calls were exposed. The original
   default test recorded **200 throttles and 10 of 60 measured pages**.
   The fixed path recorded **zero throttles and 60 measured pages** across
   all four configurations. The vision client now enforces a process-wide
   cap. The original limiter tests exercised gates individually.
   [Concurrency outcome](05-vision-concurrency.md)
5. **Terminal pages mishandled by settlement.** Both runners watched only the
   measured count. A job containing fixture page 97 reached **96 measured
   and one failed** but timed out as stuck. It now completes with the same
   **960.00 sq ft partial total** in the controlled experiment. A persistent
   progress outage also exposed premature completion with a pending page
   even after deduplication. The job now settles with **one done, zero
   failed, and four attempted notifications**. The scheduler uses terminal
   page states and surfaces real measurement failures separately. The
   starter suite covered success and permanent errors independently.
   [Settlement outcome](04-job-settlement.md)
6. **Job identity conflicts and cache scope.** Concurrent identical requests
   both passed the existence check, and one failed inserting the job.
   Atomic creation improved acceptance from **1/2 to 2/2 with one run**.
   A replay submitted at scale 96 once returned the old scale-48 job and
   now returns a validation error. A second database with its own scale-96
   job also once received a cached scale-48 status and now returns 96.
   Sequential identical replay was the only case covered by the starter
   suite. These issues need overlapping submissions, changed parameters
   under the same ID, or colliding IDs between database instances.
   [Job identity outcome](07-api-job-identity.md)
7. **Input and status inaccuracies.** Scale **48.9 became 48**, page count
   **2.9 became 2**, and infinite scale raised an overflow error. All now
   return validation errors while integral numeric strings still work.
   A stored local noon at UTC−06:00 displayed as **12:00Z instead of
   18:00Z**. New writes carry an offset and the serializer converts
   historical local values using the configured zone. A settled 97-page
   job with one unreadable page now shows **100.0% processed instead of
   99.0%**, with the failure count still visible. The starter tests used
   ordinary integer inputs, checked only the timestamp suffix, and tested
   progress on an all-success job. [API and reporting outcome](06-api-reporting.md)

## Ruled out

- **Square-metre conversion and rounding.** The original API summed three
  stored values of 10.25 sq ft and displayed **2.86 sq m**, as expected
  when rounding after conversion. The original aggregate tests also passed
  on exact fixture totals, including **60.75 sq ft** and an empty **0.00 sq ft**.
  Duplicate rows altered what was summed. [Reporting control](../experiments/outputs/06-api-before.txt)
- **A lost increment inside the active SQLite counter.** The original
  repository produced **800 increments from 32 threads doing 25 each**.
  The legacy file's unused read-then-write helper has no callers. The
  reproduced error was an extra increment on duplicate storage.
  [Original controls](../experiments/outputs/08-part-one-verification.txt)
- **TTL expiration or blanket retries of unreadable pages.** The original
  cache expired its entry after a 1.5 s clock advance on a 1 s TTL. The
  original scheduler invoked a permanently failing page **once** with
  four attempts available. The stale measurement required a false memo hit,
  and the unreadable-page delay was in settlement.
  [Original controls](../experiments/outputs/08-part-one-verification.txt)

## Verification and AWS equivalents

The original suite passed **28 tests**. The fixed suite passed **52 tests**
including 24 experiment checks. The final CLI run processed a 120-page set,
returned **119 measurements and one failed page**, and printed **26,931.02
sq ft**. The controlled publisher and timeout experiments isolate those
conditions from the CLI's randomized dependency behavior. The vision service
file matches the supplied original byte for byte.
[Run commands and saved outputs](../experiments/README.md#08--final-part-1-verification)

For a vision account shared across jobs and environments, enforce admission
through a common service or a DynamoDB-backed pool of ten conditional
permits. Every caller to that account must use the same pool. Permit owners
release their own slot after the call. Expiry must account for the maximum
time vision could still be processing after a Lambda times out. A Step
Functions Map bounds the fan-out of one execution. Lambda workers also need
a persistent rendered-input memo, a job-and-page conditional write for
results, a transaction for coupled counters, and durable terminal state.
Independent notification delivery with bounded retries can keep publishing
outages from changing stored measurements.
[Deployment design details](05-vision-concurrency.md#applying-the-fix-across-aws-environments)

## Customer-success note

We found problems that could make a plan total wrong or make a job take
longer than expected. Some jobs could reuse measurements from a different
drawing scale, count a sheet twice after a retry, or treat two sheets in
a large set as the same drawing.

We’ve corrected those paths. Once the update is available in your account,
rerun any takeoff you plan to rely on that was calculated before the update.
Use the new total once the job finishes and shows that every sheet was
measured. If any sheets are listed as unreadable, the total covers only
the sheets we could measure. A rerun creates a new total. Previously saved
figures and exports still reflect the earlier calculation.

## Confidence and next check

I’m confident the local fixture reproduces these issues and the fixes address
the cases tested. I have lower confidence that these account for every
production complaint. There are no affected job IDs, real drawings, release
telemetry, or cross-environment traces here. The experiments also stop short
of production migrations or a historical repair. I suspect the latency
dashboard may mix admission wait with vision processing time because the
local `vision.analyze` timer includes both. I have not verified production
metric wiring or established that this explains a green dashboard.

Next I would sample affected-window jobs and compare stored page identities
and measurements with a cold rerun, then line up vision throttles, admission
wait, publish failures, and job-duration percentiles by environment. An
affected job whose original result matches a cold rerun on every page,
with one row per page and distinct correct drawing inputs, would make me
look for a different explanation for that customer's wrong total.
