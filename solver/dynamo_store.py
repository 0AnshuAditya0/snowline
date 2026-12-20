"""DynamoDB plan store. Table: pk=session (S), sk=version (N).
Works against real AWS or a local emulator via AWS_ENDPOINT_URL."""
import json
import os

import boto3
from boto3.dynamodb.conditions import Key
from botocore.exceptions import ClientError

from solver.plans import PlanExists

TABLE = os.environ.get("SNOWLINE_TABLE", "snowline-plans")


def _resource():
    kw = {"region_name": os.environ.get("AWS_REGION", "ap-south-1")}
    ep = os.environ.get("SNOWLINE_DDB_ENDPOINT") or os.environ.get("AWS_ENDPOINT_URL")
    if ep:
        kw["endpoint_url"] = ep
    return boto3.resource("dynamodb", **kw)


def ensure_table():
    ddb = _resource()
    try:
        ddb.Table(TABLE).load()
        return
    except ClientError as e:
        if e.response["Error"]["Code"] != "ResourceNotFoundException":
            raise
    ddb.create_table(
        TableName=TABLE,
        KeySchema=[{"AttributeName": "session", "KeyType": "HASH"},
                   {"AttributeName": "version", "KeyType": "RANGE"}],
        AttributeDefinitions=[{"AttributeName": "session", "AttributeType": "S"},
                              {"AttributeName": "version", "AttributeType": "N"}],
        BillingMode="PAY_PER_REQUEST",
    )
    ddb.Table(TABLE).wait_until_exists()


class DynamoPlanStore:
    def __init__(self, session):
        self.session = session
        self.table = _resource().Table(TABLE)

    def save(self, record):
        try:
            self.table.put_item(
                Item={"session": self.session, "version": record["version"],
                      "doc": json.dumps(record)},
                ConditionExpression="attribute_not_exists(#s)",
                ExpressionAttributeNames={"#s": "session"},
            )
        except ClientError as e:
            if e.response["Error"]["Code"] == "ConditionalCheckFailedException":
                raise PlanExists(f"plan v{record['version']} already exists")
            raise

    def load(self, v):
        r = self.table.get_item(Key={"session": self.session, "version": v},
                                ConsistentRead=True)
        return json.loads(r["Item"]["doc"])

    def versions(self):
        r = self.table.query(KeyConditionExpression=Key("session").eq(self.session),
                             ProjectionExpression="version", ConsistentRead=True)
        return sorted(int(i["version"]) for i in r["Items"])

    def latest(self):
        r = self.table.query(KeyConditionExpression=Key("session").eq(self.session),
                             ScanIndexForward=False, Limit=1, ConsistentRead=True)
        return json.loads(r["Items"][0]["doc"]) if r["Items"] else None