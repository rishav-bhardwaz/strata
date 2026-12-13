# strata

**A contract-first, engine-agnostic data warehouse toolkit.** Producers publish
through versioned data contracts into an immutable landing zone; strata loads
every batch into raw exactly once, reconciles what landed against what was
sent, and builds a dbt medallion layer on top - on DuckDB or Postgres, from
the same code.

```mermaid
flowchart LR
    subgraph producer["producer (e.g. trawl)"]
        P[Publisher<br/>validate + batch]
        K[KeyIndexReader]
    end
    subgraph lz["landing zone (S3 / disk)"]
        L[(landing/<br/>content-addressed batches)]
        I[(indexes/<br/>known keys)]
    end
    subgraph wh["warehouse (DuckDB / Postgres)"]
        R[(raw<br/>append-only, per contract version)]
        M[(meta.batch_receipts)]
        S[staging] --> N[intermediate] --> T[marts]
    end
    P -- "strata.batch/1" --> L
    L -- "Loader: re-validate,<br/>evolve, insert + receipt" --> R
    R --> S
    R -. "publish_key_index" .-> I
    I -.-> K
    L & M & R -. reconcile .- X{{drift?}}
```

## Why it is built this way

| Decision | Because |
|---|---|
| **Contracts are code, locked in git** | A producer cannot silently change a published schema; `contracts.lock.json` + CI turns a breaking change into a failed build, not a broken dashboard. |
| **Producers write files, not rows** | No producer holds a database connection. A Lambda that dies mid-run leaves complete objects or nothing. |
| **Batches are content-addressed** | Re-sending a batch yields the same id and object key, so at-least-once delivery has an exactly-once effect. |
| **The warehouse re-validates** | Raw only ever contains rows that pass the contract, whatever the producer's version. |
| **Raw is append-only** | Every observation is kept; "latest version" and dedup are dbt's job and can always be rebuilt. |
| **Reconciliation is a command** | "Are we in sync?" is answered by counting landing objects, receipts and raw rows - not assumed. |
| **Engines and storage are plugins** | Built-ins load through the same entry points a third party would use. |

## Quick start

```bash
uv sync --all-extras
make demo          # synthetic data -> landing -> raw -> dbt build (DuckDB)
make check         # ruff, mypy --strict, pytest, contract lock check
```

`make demo` publishes ten runs over three sources through the real SDK, loads
them, and builds the marts - including `mart_ops__source_health`, which flags
the run where one source silently returned nothing.

```bash
uv run strata contracts list
uv run strata contracts show jobs.posting
uv run strata contracts ddl jobs.posting --dialect postgres
uv run strata sync -w duckdb:///$PWD/warehouse.duckdb -l file://$PWD/.landing
```

Load a real producer's output (for example a local trawl run) and build the marts:

```bash
make sync LANDING=file:///path/to/trawl/.landing    # load -> index -> reconcile
make dbt                                            # staging -> intermediate -> marts
```

## For producers

```python
from strata.contracts.jobs import JobPostingV1
from strata.sdk import KeyIndexReader, LandingSink, Producer, Publisher
from strata.storage import open_storage

storage = open_storage("s3://my-landing-bucket")
known = KeyIndexReader(storage).load(JobPostingV1)  # skip work already done

publisher = Publisher(LandingSink(storage), Producer("trawl", "0.1.0"))
report = publisher.publish(JobPostingV1, rows, partition={"run_id": run_id, "unit_id": unit_id})
report.accepted, report.rejected, report.rejections  # bad rows never sink the batch
```

Install just the SDK with `pip install "strata[s3] @ git+https://github.com/rishav-bhardwaz/strata@v0.1.0"`.
No DuckDB, Postgres driver or dbt comes along.

## Not just jobs

The jobs and ops contracts are just the domains that ship in the box. Any
domain plugs in the same way: [`examples/food_delivery`](examples/food_delivery)
adds restaurants, order lifecycles and rider GPS pings from its own package,
with no change to strata, and `make demo` there runs it end to end.

## Layout

```
src/strata/
  contracts/   logical types, Contract base, registry, compat diff, lock, built-in domains
  storage/     Storage ABC; local disk and S3; URI resolution through plugins
  sdk/         batch envelope, publisher, sinks, key index      <- what producers import
  engine/      dialects + adapters (DuckDB, Postgres); URL resolution through plugins
  loader/      schema-evolution planner, receipts, exactly-once loader
  ops/         reconciliation, key-index publishing
  runtime/     AWS Lambda entry point for the scheduled cycle
  cli.py       the `strata` command
transform/     dbt: staging -> intermediate -> marts, cross-engine macros
infra/         Terraform: landing zone, warehouse-cycle Lambda, dev environment
docs/          architecture, contracts, extending, operations, ADRs
examples/      a non-jobs domain (food delivery) as an installable plugin
```

## Documentation

- [Architecture](docs/ARCHITECTURE.md) - layers, data flow, guarantees
- [Contracts](docs/CONTRACTS.md) - writing, versioning and evolving contracts
- [Extending](docs/EXTENDING.md) - new contracts, engines and storage backends as plugins
- [Operations](docs/OPERATIONS.md) - the cycle, reconciliation issues, replays, alarms
- [Decision records](docs/adr/)
