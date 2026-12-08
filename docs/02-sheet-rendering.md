# Sheet numbering in large sets

**Issue.** The renderer advanced the letter every 100 pages but wrapped the
number every 99. A 500-page set produced only 491 unique inputs for 495
renderable pages. For example, pages 100 and 199 both reached vision as B-01
and both measured 82.19 sq ft. The first duplicate pair occurs at 199 pages.
Existing worker tests checked that the same page renders consistently.

**Fix.** Derive both the series and the position from a single division by
100. The run now yields 495 distinct inputs. Page 100 still measures
82.19 sq ft, and page 199 measures 339.70 sq ft. All five intentionally
corrupt pages still fail to render.

**Decisions and tradeoffs.** Preserve the documented examples A-01 at page 1
and B-51 at page 150. This puts pages 1–99 in series A and starts each
subsequent series at a multiple of 100. The memo key now hashes the exact
vision input, which includes the drawing scale addressed in step 1. This
adds a hash computation and makes old keys cold, while identical reuploads
still reuse measurements. Existing stored totals require a rerun.

[Experiment and command output](../experiments/README.md#02--duplicated-rendered-sheets)
