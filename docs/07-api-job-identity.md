# API job identity and replay

**Concurrent replay.** The API checked for a job before inserting it. Two
requests using separate SQLite connections could both see no job, and one
then failed with an integrity error. With atomic insert-if-absent, both
identical submissions succeed and the fixture still records one run and
two page rows. Existing tests replayed the request sequentially.

**Changed replay.** A submission with an existing job ID and scale 96
silently returned the scale-48 job. The API now compares normalized page
count, scale and sheet size. Equivalent requests still return the existing
job. Changed parameters return a validation error through the existing
HTTP 400 mapping.

**Status lookup.** A cache entry for scale 48 leaked into a second database,
where the same job ID belonged to scale 96. A third, empty database also
returned the cached job. Cache entries and local wait events are now scoped
to the database instance. The 250 ms configured TTL still applies to
repeated polls. Separate connections to the same file keep independent
caches and local wait events.

[Experiment and command output](../experiments/README.md#07--api-job-identity)
