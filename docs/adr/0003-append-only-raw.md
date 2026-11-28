# 3. Raw is append-only; "latest" is computed in dbt

Status: accepted

## Context

Upserting into raw on the business key loses history (when did the salary
change? how often was this job seen?) and makes replays order-sensitive.

## Decision

The loader only inserts. Every observation of a record is a row, tagged with
its batch and a content hash that ignores volatile fields. Staging models pick
the latest row per key and aggregate the history.

## Consequences

- Replays and duplicate deliveries are harmless; reconciliation is a count.
- Raw grows with every observation. Producers mitigate this by publishing a
  light `jobs.sighting` for already-known keys instead of the full posting.
- Staging must use window functions; macros keep them portable across engines.
