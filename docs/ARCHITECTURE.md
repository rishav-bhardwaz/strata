# Architecture

strata is layered so that each layer depends only on the ones below it:

```
contracts  ->  storage  ->  sdk  ->  engine  ->  loader  ->  ops  ->  cli / runtime
```

Producers import only `contracts` and `sdk` (plus `storage` to open a URI).
Everything from `engine` down is the warehouse's private business, and the
packaging reflects it: `strata[s3]` gives a producer the SDK without DuckDB,
psycopg or dbt.

## Data flow

1. **Publish.** A producer validates rows against a contract (`Publisher`).
   Invalid rows are rejected one by one and reported; valid rows are cut into
   batches bounded by count *and* bytes.
2. **Land.** Each batch is serialised as a gzip `strata.batch/1` envelope and
   written to `landing/<contract>/v<n>/dt=<day>/<batch_id>.json.gz`. The batch
   id hashes the contract, producer, partition, sequence and record hashes, so
   the same batch always gets the same key.
3. **Load.** The loader lists landing objects, skips the ones it already has a
   receipt for (without downloading them), re-validates each record and its
   hash, evolves the raw table if the contract grew, and inserts rows plus a
   receipt in one transaction.
4. **Index.** For each contract the distinct business keys in raw are written
   to `indexes/<contract>/v<n>/keys.bin.gz`. Producers read this to skip work.
5. **Reconcile.** Landing objects, receipts and raw row counts are compared;
   any disagreement is an issue and fails the cycle.
6. **Transform.** dbt builds staging (latest version per key, sighting
   history), intermediate (cross-source fingerprints) and marts (deduplicated
   postings, companies, sightings, source health).

## Guarantees and how they are kept

| Guarantee | Mechanism | Tested in |
|---|---|---|
| A published contract never breaks | `contracts.lock.json`, `strata contracts check` in CI | `tests/contracts/test_lock.py` |
| Re-delivery never duplicates | content-addressed batch id + receipt in the same transaction | `tests/loader/test_loader.py` |
| Raw only holds valid rows | loader re-validates and re-hashes every record | `test_tampered_records_reject_the_whole_batch` |
| A poison batch is judged once | rejected batches are receipted too | same |
| Schema growth is automatic, breakage is not | `plan_table` adds nullable columns, refuses the rest | `tests/loader/test_evolve.py` |
| Sync is measurable | three-way reconciliation | `tests/ops/test_reconcile.py` |
| Both engines behave the same | the engine test suite is parametrised over every configured engine | `tests/conftest.py` |

## The raw layer

One table per contract *version*: `raw.jobs__posting_v1`. Contract columns are
typed from logical types; four system columns are added:

| column | meaning |
|---|---|
| `_batch_id` | the batch this row arrived in (joins to `meta.batch_receipts`) |
| `_record_hash` | content hash excluding volatile fields - equal hash, same content |
| `_producer` | `name/version` of the producer |
| `_loaded_at` | when the loader inserted it (used for dbt source freshness) |

Nothing ever updates or deletes raw rows. A new contract version gets a new
table; staging models union versions when that happens.

## Why not write straight to the database?

Because then every producer needs credentials, network access and a driver,
and every partial failure leaves the database half-written. With a landing
zone the producer's only job is "put an object"; the warehouse decides when
and how to load it, and can replay any window by deleting receipts.

## The dbt layer

```
sources: raw.*, meta.batch_receipts
staging/        stg_jobs__postings     latest version per job_key + history
                stg_jobs__sightings    (job_key, run_id) grain from both contracts
                stg_ops__unit_outcomes latest report per unit
intermediate/   int_jobs__fingerprinted   normalised title|company|location -> posting_id
marts/jobs/     mart_jobs__postings    one row per real-world posting across sources
                dim_jobs__companies
                fct_jobs__sightings
marts/ops/      mart_ops__source_health   run-over-run volume baseline per source
```

Engine differences (JSON access, array joins) are isolated in
`transform/macros/cross_dialect.sql` behind `adapter.dispatch`, so adding an
engine means adding `<engine>__` macro implementations, not editing models.
