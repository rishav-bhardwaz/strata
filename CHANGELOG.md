# Changelog

## Unreleased

- `examples/food_delivery`: a non-jobs domain (restaurants, order events,
  rider pings) as a standalone contract plugin, with a simulation, queries and
  a test that runs it end to end.

## 0.1.2

- The loader creates the raw table of every registered contract before loading, so
  dbt builds on a brand-new warehouse whose first batches lack some contracts.
- dbt generic tests use the `arguments:` property (dbt >= 1.10.5).

## 0.1.1

- Ship a `py.typed` marker so producers type-check against strata's contracts and SDK.

## 0.1.0

First release.

- Contracts: logical types, `Contract`/`ContractSpec`, versioned registry with
  entry-point discovery, additive-only compatibility diff, `contracts.lock.json`.
- Built-in contracts: `jobs.posting@v1`, `jobs.sighting@v1`, `ops.unit_outcome@v1`.
- Storage: local disk and S3, resolved from URIs.
- SDK: content-addressed `strata.batch/1` envelope, `Publisher` with per-row
  rejection and count/byte-bounded batching, landing/callback/memory sinks,
  exact `KeyIndex`.
- Engines: DuckDB and Postgres adapters behind one interface and test suite.
- Loader: exactly-once landing-to-raw with re-validation, receipts and
  automatic nullable-column evolution.
- Ops: three-way reconciliation, key-index publishing, `strata` CLI, Lambda runtime.
- dbt: staging, cross-source fingerprinting, postings/companies/sightings marts,
  run-over-run source health with silent-block detection.
- Terraform: landing zone, warehouse-cycle Lambda, dev environment.
