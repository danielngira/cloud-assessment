# Part 2 cloud workflow

**Built.** Terraform defines a Standard Step Functions workflow, Lambda,
an on-demand DynamoDB table and scoped IAM roles. The worker keeps the
first measurement for each job and page. The smoke script uses different
execution names for the same job, checks the three rows after each run,
and checks for resource absence after teardown.

**Verified locally.** Formatting passed. Two offline checks passed using
test doubles for DynamoDB and the AWS CLI.

**Verified on AWS.** In `us-east-2`, Terraform created all eight resources
and both Standard workflow executions succeeded. The two executions used
the same job ID and different execution names. Each strongly consistent
DynamoDB query returned exactly three rows with areas of 10, 20, and 30
sq ft. Terraform destroyed all eight resources, the state list was empty,
and the final AWS checks confirmed resource absence.

[Cloud proof](../cloud/CLOUD-PROOF.md)
