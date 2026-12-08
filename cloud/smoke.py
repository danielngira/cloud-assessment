"""Exercise an applied stack, or verify that its resources were deleted."""

import argparse
import json
import shlex
import subprocess
import time
from datetime import datetime, timezone
from uuid import uuid4


class Aws:
    def __init__(self, region):
        self.region = region

    def call(self, *args, missing=None):
        command = ["aws", "--region", self.region, "--no-cli-pager", "--output", "json", *args]
        print(shlex.join(command), flush=True)
        result = subprocess.run(command, text=True, capture_output=True, timeout=30)
        if result.returncode:
            print(result.stderr.strip(), flush=True)
            if missing and f"({missing})" in result.stderr:
                return None
            raise SystemExit(result.returncode)
        return json.loads(result.stdout)


def run_execution(aws, arn, name, payload):
    execution = aws.call(
        "stepfunctions", "start-execution", "--state-machine-arn", arn,
        "--name", name, "--input", json.dumps(payload),
    )
    deadline = time.monotonic() + 150
    while time.monotonic() < deadline:
        result = aws.call(
            "stepfunctions", "describe-execution", "--execution-arn", execution["executionArn"],
            "--query", "{status:status,error:error,cause:cause}",
        )
        print(json.dumps(result), flush=True)
        if result["status"] == "SUCCEEDED":
            return
        if result["status"] != "RUNNING":
            raise SystemExit(f"Execution {name} ended with {result['status']}")
        time.sleep(2)
    raise SystemExit(f"Timed out waiting for execution {name}")


def query_rows(aws, name, job_id):
    items = aws.call(
        "dynamodb", "query", "--table-name", name, "--consistent-read",
        "--key-condition-expression", "job_id = :job",
        "--expression-attribute-values", json.dumps({":job": {"S": job_id}}),
        "--query", "Items",
    )
    rows = [
        {
            "job_id": item["job_id"]["S"],
            "page_no": int(item["page_no"]["N"]),
            "area_sqft": int(item["area_sqft"]["N"]),
        }
        for item in items
    ]
    print(json.dumps(rows, indent=2), flush=True)
    expected = [
        {"job_id": job_id, "page_no": page, "area_sqft": page * 10}
        for page in (1, 2, 3)
    ]
    if rows != expected:
        raise SystemExit(f"Expected exactly three rows for {job_id} with areas 10, 20 and 30")


def verify_destroyed(aws, arn, table_name, prefix):
    for missing, args in (
        ("StateMachineDoesNotExist", ("stepfunctions", "describe-state-machine", "--state-machine-arn", arn)),
        ("ResourceNotFoundException", ("dynamodb", "describe-table", "--table-name", table_name)),
        ("ResourceNotFoundException", ("lambda", "get-function", "--function-name", f"{prefix}-worker")),
        ("NoSuchEntity", ("iam", "get-role", "--role-name", f"{prefix}-worker")),
        ("NoSuchEntity", ("iam", "get-role", "--role-name", f"{prefix}-workflow")),
    ):
        if aws.call(*args, missing=missing) is not None:
            raise SystemExit(f"Still present: {args[-1]}")
    group_name = f"/aws/lambda/{prefix}-worker"
    groups = aws.call("logs", "describe-log-groups", "--log-group-name-prefix", group_name)
    if any(group["logGroupName"] == group_name for group in groups["logGroups"]):
        raise SystemExit(f"Still present: {group_name}")
    print(f"Absent: {group_name}. All managed AWS resources verified absent.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("region")
    parser.add_argument("state_machine_arn")
    parser.add_argument("table_name")
    parser.add_argument("--verify-destroyed", metavar="STACK_PREFIX")
    args = parser.parse_args()
    print(f"{datetime.now(timezone.utc).isoformat()} region={args.region}", flush=True)
    aws = Aws(args.region)
    if args.verify_destroyed:
        verify_destroyed(aws, args.state_machine_arn, args.table_name, args.verify_destroyed)
        return

    workflow = aws.call(
        "stepfunctions", "describe-state-machine",
        "--state-machine-arn", args.state_machine_arn, "--query", "type",
    )
    if workflow != "STANDARD":
        raise SystemExit(f"Expected a STANDARD state machine, got {workflow!r}")
    payload = {"job_id": f"job-{uuid4().hex}", "pages": [1, 2, 3]}
    for index in (1, 2):
        name = f"{payload['job_id']}-run-{index}"
        run_execution(aws, args.state_machine_arn, name, payload)
        query_rows(aws, args.table_name, payload["job_id"])
    print("Both executions succeeded and each query returned the same three results.")


if __name__ == "__main__":
    main()
