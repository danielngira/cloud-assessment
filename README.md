# Cloud software engineer assessment

[Assignment](ASSIGNMENT.md)

## Part 1

The [investigation report](docs/PART-1-REPORT.md) ranks the findings,
explains the fixes, and includes the customer-success note. The
[experiments](experiments/README.md) contain the reproduction commands
and before-and-after output.

With pytest installed, run the fixed suite from the repository root:

```sh
cd takeoff-pipeline
python3 -m pytest -q ../experiments tests
python3 -m scripts.run_job --pages 120 --scale 48
```

The suite passed 52 tests. The CLI run finished with 119 measured pages
and one deliberately unreadable fixture page.

## Part 2

The [cloud proof](cloud/CLOUD-PROOF.md) records the live Terraform run,
both successful executions, the unchanged DynamoDB results after replay,
and the checks confirming the stack was destroyed. It also includes the
commands to repeat the run.
