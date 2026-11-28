# 2. Producers write immutable batches to a landing zone

Status: accepted

## Context

Producers (scrapers running in Lambda) are numerous, short-lived and may be
killed at any moment. Giving each one database credentials and a write path
couples their failure modes to the warehouse's and makes partial writes likely.

## Decision

Producers only ever `put` content-addressed batch objects into a landing zone
(S3 in the cloud, a directory locally). The warehouse loads them on its own
schedule. Batch ids are derived from content, so a re-sent batch has the same
id and key.

## Consequences

- Producers need one IAM permission (`s3:PutObject` on `landing/*`) and no
  driver, VPC access or secret.
- At-least-once delivery from queues becomes exactly-once in the warehouse
  via receipts.
- Loading is delayed by up to one cycle (15 minutes by default). Acceptable
  for a job board; a streaming use case would need a different sink.
