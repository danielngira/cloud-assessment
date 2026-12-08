import os

import boto3
from botocore.exceptions import ClientError

dynamodb = boto3.client("dynamodb")


def handler(event, context):
    job_id = event["job_id"]
    page_no = event["page_no"]
    area_sqft = page_no * 10
    try:
        dynamodb.put_item(
            TableName=os.environ["RESULTS_TABLE"],
            Item={
                "job_id": {"S": job_id},
                "page_no": {"N": str(page_no)},
                "area_sqft": {"N": str(area_sqft)},
            },
            ConditionExpression="attribute_not_exists(job_id)",
        )
    except ClientError as error:
        if error.response["Error"]["Code"] != "ConditionalCheckFailedException":
            raise
    return {"job_id": job_id, "page_no": page_no, "area_sqft": area_sqft}
