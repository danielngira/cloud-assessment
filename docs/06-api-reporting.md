# API inputs and reporting

| Finding | Original | Fixed |
| --- | --- | --- |
| Fractional request values | Scale 48.9 became 48 and 2.9 pages became 2 | Both return a validation error |
| Infinite scale | Raised an overflow error | Returns a validation error |
| Timestamp for noon in the configured UTC−06:00 region | Displayed 12:00Z | Displays 18:00Z for both new and historical rows |
| 97-page job with one failed page | Reported complete at 99.0% | Shows 100.0% processed and still reports one failed page |

Exact numeric parsing preserves integer-valued strings such as `"3.0"` and
`"4.8e1"`. Strict schema still controls the supported scale and range rules.
The old tests only covered an unsupported integer scale, the timestamp
suffix, and 100% completion when every page measured successfully.

New timestamps are stored with the UTC offset. Old offset-free timestamps
are interpreted in the configured deployment zone. Historical records
during a repeated fall-back hour can be ambiguous because the stored text
has no offset. The CLI summary keeps its regional clock display.

**Ruled out.** The square-metre conversion and rounding behaved correctly
in the original API. Three stored values of 10.25 sq ft produced 2.86 sq m
after conversion and rounding of the 30.75 sq ft total. The test cleared the
memo to isolate this control.

[Experiment and command output](../experiments/README.md#06--api-inputs-and-reporting)
