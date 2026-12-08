"""Offline contract checks. DynamoDB and Step Functions are test doubles."""

import importlib.util
import os
from pathlib import Path
import sys
from types import ModuleType
import unittest
from unittest.mock import patch

CLOUD = Path(__file__).resolve().parents[1] / "cloud"


def load(name):
    spec = importlib.util.spec_from_file_location(name, CLOUD / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class ClientError(Exception):
    def __init__(self, code):
        self.response = {"Error": {"Code": code}}


class Dynamo:
    def __init__(self):
        self.rows = {}

    def put_item(self, *, TableName, Item, ConditionExpression):
        assert TableName == "offline-table"
        assert ConditionExpression == "attribute_not_exists(job_id)"
        key = (Item["job_id"]["S"], Item["page_no"]["N"])
        if key in self.rows:
            raise ClientError("ConditionalCheckFailedException")
        self.rows[key] = Item


class OfflineCloudChecks(unittest.TestCase):
    def test_worker_replay_preserves_three_rows(self):
        dynamo = Dynamo()
        boto3 = ModuleType("boto3")
        boto3.client = lambda service: dynamo
        exceptions = ModuleType("botocore.exceptions")
        exceptions.ClientError = ClientError
        with patch.dict(sys.modules, {"boto3": boto3, "botocore.exceptions": exceptions}):
            worker = load("worker")
        with patch.dict(os.environ, {"RESULTS_TABLE": "offline-table"}):
            for _ in range(2):
                for page_no in (1, 2, 3):
                    result = worker.handler({"job_id": "offline", "page_no": page_no}, None)
                    self.assertEqual(result["area_sqft"], page_no * 10)
            areas = [int(item["area_sqft"]["N"]) for item in dynamo.rows.values()]
            self.assertEqual(areas, [10, 20, 30])
            print(f"Offline DynamoDB double after replay: {len(dynamo.rows)} rows, areas {areas}")
            with patch.object(dynamo, "put_item", side_effect=ClientError("AccessDeniedException")):
                with self.assertRaises(ClientError):
                    worker.handler({"job_id": "offline", "page_no": 4}, None)

    def test_smoke_runs_twice_and_queries_the_same_job(self):
        smoke = load("smoke")
        table_queries = []
        executions = []

        def call(_aws, service, action, *flags):
            if action == "describe-state-machine":
                return "STANDARD"
            if action == "start-execution":
                executions.append((flags[3], smoke.json.loads(flags[5])))
                return {"executionArn": flags[3]}
            if action == "describe-execution":
                return {"status": "SUCCEEDED"}
            self.assertEqual((service, action), ("dynamodb", "query"))
            self.assertIn("--consistent-read", flags)
            job_id = smoke.json.loads(flags[flags.index("--expression-attribute-values") + 1])[":job"]["S"]
            table_queries.append(job_id)
            return [
                {"job_id": {"S": job_id}, "page_no": {"N": str(p)}, "area_sqft": {"N": str(p * 10)}}
                for p in (1, 2, 3)
            ]

        with patch.object(smoke.Aws, "call", call):
            with patch.object(sys, "argv", ["smoke.py", "us-east-2", "local-arn", "local-table"]):
                smoke.main()
        self.assertNotEqual(executions[0][0], executions[1][0])
        self.assertEqual(executions[0][1], executions[1][1])
        self.assertEqual(table_queries, [executions[0][1]["job_id"]] * 2)


if __name__ == "__main__":
    unittest.main(verbosity=2)
