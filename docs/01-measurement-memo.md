# Measurement memo and drawing scale

**Issue.** Jobs with the same sheet size and page count could reuse another
scale's measurements. All 12 pages differed from the cold-cache reference in
the experiment, inflating the warm total from 2,386.39 to 3,108.36 sq ft.

**Fix.** Include rendered drawing scale in the memo key. The warm total now
matches the cold reference on all 12 pages, and an identical reupload still
gets 12 cache hits.

**Tradeoff.** Old keys become misses. That adds a one-time measurement cost
when an existing set is next uploaded, and previously stored job results still
need a rerun to get corrected measurements.

[Experiment and command output](../experiments/README.md#01--measurements-reused-across-drawing-scales)

Step 2 replaces the explicit scale field in the key with a digest of the
rendered input, which also captures scale. See [sheet numbering](02-sheet-rendering.md).
