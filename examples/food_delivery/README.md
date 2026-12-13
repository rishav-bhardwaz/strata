# Example: food delivery on strata

strata ships with a jobs domain because [trawl](https://github.com/rishav-bhardwaz/trawl)
was its first producer. Nothing in strata knows about jobs. This example is a
different business entirely, a food-delivery platform, plugged in from outside
the strata package with **no change to strata itself**.

```bash
cd examples/food_delivery
uv sync              # installs strata (editable, from ../..) and this package
make contracts       # food.* contracts show up next to the built-in ones
make demo            # publish an evening of orders -> strata sync -> report
```

## What it shows

| piece | file | what it demonstrates |
|---|---|---|
| contracts | [`contracts.py`](src/food_delivery/contracts.py) | a dimension (`food.restaurant`), an event stream (`food.order_event`) and telemetry (`food.rider_ping`) |
| registration | [`pyproject.toml`](pyproject.toml) | one entry point, `strata.contracts: food`, is the entire integration |
| producers | [`simulate.py`](src/food_delivery/simulate.py) | three services publishing independently through the producer SDK |
| questions | [`report.py`](src/food_delivery/report.py) | SQL over the raw tables: city volume, delivery-time p50/p90, top restaurants, cancellations |

The simulation also breaks things on purpose:

- a buggy client sends an order with a negative amount, which the contract
  rejects at publish, so it never reaches the landing zone;
- the order service retries a batch, which is content-addressed, so it lands
  and loads once.

After `make demo`, `food.duckdb` holds `raw.food__restaurant_v1`,
`raw.food__order_event_v1` and `raw.food__rider_ping_v1`, each with the
lineage columns (`_batch_id`, `_producer`, `_loaded_at`) and a receipt per batch
in `meta.batch_receipts`.

## Taking it further

- **Models.** For a real domain, put dbt models in `transform/models/staging/food/`
  and `marts/food/` (latest status per order, delivery SLA per city), the way
  the jobs domain does.
- **Evolution.** Add an optional field to `OrderEventV1` and the loader adds the
  column. A breaking change, such as renaming a field, becomes `OrderEventV2`
  in its own table. See [CONTRACTS](../../docs/CONTRACTS.md).
- **Postgres.** `uv run strata sync -w postgresql://... -l file://$PWD/.landing`
  loads the same batches into Postgres (install `strata[postgres]`). The
  report's queries are written in DuckDB SQL, so run them on DuckDB.

The test `tests/examples/test_food_delivery.py` in strata runs this example end
to end, so it cannot silently rot.
