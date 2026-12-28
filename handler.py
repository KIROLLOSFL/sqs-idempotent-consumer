"""SQS -> Lambda consumer that tolerates duplicates and partial failures.

Why: SQS standard queues deliver at least once, and by default one failed record
makes the whole batch come back. This handler (1) skips work it already did, keyed
on a business event id (not the SQS messageId), and (2) reports only the failed
records so successful ones are not retried (ReportBatchItemFailures).

The store is injected. Production uses DynamoDbStore (conditional put); tests use
MemoryStore. No AWS calls happen at import time.
"""
import json
import time


class MemoryStore:
    def __init__(self):
        self.seen = {}

    def claim(self, key, ttl_seconds):
        """Return True if this call is the first to claim the key."""
        if key in self.seen:
            return False
        self.seen[key] = True
        return True

    def release(self, key):
        self.seen.pop(key, None)


class DynamoDbStore:
    """Conditional put on a table with partition key `pk` and a TTL attribute `expires_at`."""

    def __init__(self, table):
        self.table = table  # boto3 Table resource, passed in

    def claim(self, key, ttl_seconds):
        from botocore.exceptions import ClientError  # imported only when used
        try:
            self.table.put_item(
                Item={"pk": key, "expires_at": int(time.time()) + ttl_seconds},
                ConditionExpression="attribute_not_exists(pk)",
            )
            return True
        except ClientError as err:
            if err.response["Error"]["Code"] == "ConditionalCheckFailedException":
                return False
            raise

    def release(self, key):
        self.table.delete_item(Key={"pk": key})


def make_handler(store, process, ttl_seconds=86400):
    def handler(event, context=None):
        failures = []
        for record in event.get("Records", []):
            message_id = record["messageId"]
            try:
                body = json.loads(record["body"])
                key = f'{body["tenant"]}#{body["event_id"]}'
            except (ValueError, KeyError, TypeError):
                failures.append({"itemIdentifier": message_id})  # poison -> DLQ after maxReceiveCount
                continue
            if not store.claim(key, ttl_seconds):
                continue  # duplicate delivery: already handled, acknowledge quietly
            try:
                process(body)
            except Exception:
                store.release(key)  # let a retry run the work again
                failures.append({"itemIdentifier": message_id})
        return {"batchItemFailures": failures}

    return handler
