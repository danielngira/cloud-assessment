# AWS workflow evidence

Verified live in `us-east-2` on 2026-12-08. The run started at
`05:34:56Z`, the smoke test started at `05:35:28.641997Z`, and teardown
verification started at `05:37:12.880926Z`. The AWS account ID is redacted
in the excerpts below.

## Deployment

Commands and relevant output from the live run:

```text
$ terraform fmt -check -no-color
$ terraform init -input=false -no-color
- Using previously-installed hashicorp/archive v2.8.1
- Using previously-installed hashicorp/aws v6.75.0
Terraform has been successfully initialized!
$ terraform validate -no-color
Success! The configuration is valid.
$ terraform apply -auto-approve -input=false -no-color
Plan: 8 to add, 0 to change, 0 to destroy.
Apply complete! Resources: 8 added, 0 changed, 0 destroyed.
state_machine_arn = "arn:aws:states:us-east-2:<ACCOUNT_ID>:stateMachine:revailo-1d0d7075bcd3-workflow"
table_name = "revailo-1d0d7075bcd3-results"
```

The formatting check exited successfully without output. STS confirmed
the caller's identity before apply.

## Initial execution and replay

```sh
python3 smoke.py "$TF_VAR_region" "$state_machine_arn" "$table_name"
```

The script checked that the workflow was Standard and submitted pages
`[1, 2, 3]` twice for job `job-4cfaec4fa4ed40d5a5e8b45a4696888e`.
The execution names ended in `-run-1` and `-run-2`. Each
`stepfunctions describe-execution` call returned the following final status:

```json
{"status": "SUCCEEDED", "error": null, "cause": null}
```

After each execution, the script ran this strongly consistent query by job ID:

```sh
aws --region us-east-2 --no-cli-pager --output json dynamodb query \
  --table-name revailo-1d0d7075bcd3-results --consistent-read \
  --key-condition-expression 'job_id = :job' \
  --expression-attribute-values '{":job": {"S": "job-4cfaec4fa4ed40d5a5e8b45a4696888e"}}' \
  --query Items
```

The script printed the following rows after the first execution:

```json
[
  {"job_id": "job-4cfaec4fa4ed40d5a5e8b45a4696888e", "page_no": 1, "area_sqft": 10},
  {"job_id": "job-4cfaec4fa4ed40d5a5e8b45a4696888e", "page_no": 2, "area_sqft": 20},
  {"job_id": "job-4cfaec4fa4ed40d5a5e8b45a4696888e", "page_no": 3, "area_sqft": 30}
]
```

The query after replay printed:

```json
[
  {"job_id": "job-4cfaec4fa4ed40d5a5e8b45a4696888e", "page_no": 1, "area_sqft": 10},
  {"job_id": "job-4cfaec4fa4ed40d5a5e8b45a4696888e", "page_no": 2, "area_sqft": 20},
  {"job_id": "job-4cfaec4fa4ed40d5a5e8b45a4696888e", "page_no": 3, "area_sqft": 30}
]
```

## Teardown

```text
$ terraform destroy -auto-approve -input=false -no-color
Plan: 0 to add, 0 to change, 8 to destroy.
Destroy complete! Resources: 8 destroyed.
$ terraform state list
$ python3 smoke.py "$TF_VAR_region" "$state_machine_arn" "$table_name" --verify-destroyed "$TF_VAR_name"
2026-12-08T05:37:12.880926+00:00 region=us-east-2
Absent: /aws/lambda/revailo-1d0d7075bcd3-worker. All managed AWS resources verified absent.
```

`terraform state list` produced no output. The final AWS checks returned
`StateMachineDoesNotExist` for Step Functions, `ResourceNotFoundException`
for DynamoDB and Lambda, and `NoSuchEntity` for both IAM roles. Terraform
reported deleting both inline policies, and the CloudWatch Logs lookup
confirmed the worker log group was absent.

## Commands for a live run

From a Bash shell in `cloud/`, use an authenticated AWS profile with
access to the AWS and Terraform endpoints. Set up a fresh prefix so this
run has its own resources. Keep the terminal output for the submission.
The EXIT trap attempts teardown if apply or smoke verification fails.

```bash
set -euo pipefail
export TF_VAR_region=us-east-2
export TF_VAR_name="revailo-$(python3 -c 'import uuid; print(uuid.uuid4().hex[:12])')"
export AWS_PAGER=""

date -u '+%Y-%m-%dT%H:%M:%SZ'
aws sts get-caller-identity --region "$TF_VAR_region"
terraform fmt -check -no-color
terraform init -input=false -no-color
terraform validate -no-color

trap 'terraform destroy -auto-approve -input=false -no-color' EXIT
terraform apply -auto-approve -input=false -no-color
state_machine_arn="$(terraform output -raw state_machine_arn)"
table_name="$(terraform output -raw table_name)"
python3 smoke.py "$TF_VAR_region" "$state_machine_arn" "$table_name"

terraform destroy -auto-approve -input=false -no-color
trap - EXIT
terraform state list
python3 smoke.py "$TF_VAR_region" "$state_machine_arn" "$table_name" \
  --verify-destroyed "$TF_VAR_name"
```

The smoke script prints the exact AWS CLI calls. It requires two
`SUCCEEDED` executions with different execution names and the same job ID.
After each execution it performs a strongly consistent DynamoDB query
using that job ID and requires exactly these rows:

| Page | Area (sq ft) |
| --- | ---: |
| 1 | 10 |
| 2 | 20 |
| 3 | 30 |

After destroy, `terraform state list` should be empty. The AWS check
expects service-specific not-found errors for the state machine, Lambda,
DynamoDB table and both roles. The inline policies are attached to those
roles. It also checks that the worker log group is absent. Retry the
read-only checks if deletion is still propagating.

## Implementation and next failure mode

The STANDARD state machine uses an Inline Map and invokes Lambda once per
page. The Lambda uses a conditional put on the composite key
`(job_id, page_no)`. It treats an existing row as success while allowing
other DynamoDB errors to surface. Terraform creates the worker log group
and grants access only to the table, worker function and worker log
streams required by each role. The Map's concurrency of three is local to
one execution. [Inline Map](https://docs.aws.amazon.com/step-functions/latest/dg/state-map-inline.html) · [Conditional writes](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/Expressions.ConditionExpressions.html)

The live run covered sequential replay. It did not exercise overlapping
executions or interrupt a worker after a successful DynamoDB write.
I would test the worker interruption next. Then I would replay the same job and verify
that the original page stays intact, any missing pages are written, and
the second execution succeeds.
