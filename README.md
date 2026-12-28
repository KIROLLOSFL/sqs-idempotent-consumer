# SQS + Lambda idempotent consumer (reference example)

A small, original reference implementation for a common production problem: SQS standard queues deliver at least once, and by default one failed record sends the whole batch back.

This is a demonstration written for a portfolio. It is not client work, and nothing here claims results from a real deployment.

## What it does
- Skips work already done, keyed on a business event id (`tenant#event_id`), not the SQS `messageId`.
- Returns `batchItemFailures` so only failed records are retried (ReportBatchItemFailures).
- Releases the claim when processing fails, so a retry can run again.
- Sends malformed messages back until the queue's redrive policy moves them to the dead-letter queue.

## Run the tests (offline, no AWS)
    python3 test_handler.py

## Infrastructure
`terraform/main.tf` sets a main queue plus dead-letter queue, a visibility timeout of 6x the function timeout (AWS guidance), a TTL idempotency table and the event source mapping with partial-batch reporting. It has not been applied or validated here, so run `terraform validate` and `plan` before relying on it.

## Limits
- A conditional-put claim gives at-most-once starts, not exactly-once effects. If a side effect is not itself idempotent, add a transactional outbox or an idempotent downstream call.
- FIFO queues need different handling (stop at the first failure and report it with the rest of the group).
