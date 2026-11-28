# Operations

## The cycle

`strata sync` (locally) and the `warehouse-cycle` Lambda (in AWS) run the same
three steps: **load -> index -> reconcile**. The Lambda raises when
reconciliation finds drift, so its `Errors` metric is the single alarm.

The schedule ships **disabled**. Enable it (`schedule_enabled = true`) only
after a hand-invoked cycle has loaded real producer output.

## Reading `strata reconcile`

| issue | meaning | what to do |
|---|---|---|
| `missing` | a landing object has no receipt | Usually just not loaded yet - run `strata load`. If it persists, the loader is failing on it: check the cycle's logs. |
| `partial` | receipt count differs from raw rows | Rows were deleted from raw by hand, or a load was interrupted outside a transaction. Delete the receipt and reload the object. |
| `orphan` | raw rows whose batch has no receipt | Someone deleted receipts. Do **not** reload - restore receipts or rebuild the table. |
| `rejected` | the loader refused a batch (warning) | Read the detail. A producer bug: fix the producer; the next batch gets a new id. |

## Replaying a window

Raw is append-only and staging takes the latest row per key, so replaying is
safe. To reload specific batches:

```sql
DELETE FROM raw.jobs__posting_v1 WHERE _batch_id IN (...);
DELETE FROM meta.batch_receipts WHERE batch_id IN (...);
```

then `strata load`. The objects are still in the landing zone (they expire
after `landing_expire_after_days`, 400 by default).

## Publishing a breaking contract change

1. Add `FooV2` next to `FooV1`; do not edit `FooV1`.
2. `strata contracts lock` and commit the lock with the code.
3. Ship the warehouse first (it can load both versions), then producers.
4. Union `v1` and `v2` in the staging model.
5. Retire `FooV1` only when no producer emits it and its raw table is archived.

## Rotating the warehouse password

Update the Secrets Manager value. The Lambda caches the URL for at most five
minutes (`SECRET_TTL_SECONDS`), so no deploy is needed.
