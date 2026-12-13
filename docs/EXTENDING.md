# Extending strata

Every extension point is a Python entry-point group. strata's own built-ins
are registered in `pyproject.toml` exactly the way a plugin would be, so a
plugin has the same powers as built-in code.

| group | value must be | looked up by |
|---|---|---|
| `strata.contracts` | a `Contract` subclass, or an iterable of them | name, at registry discovery |
| `strata.engines` | a `WarehouseAdapter` subclass | URL scheme (`duckdb://`, `postgresql://`) |
| `strata.storage` | a `Storage` subclass | URI scheme (`file://`, `s3://`) |

## A new contract domain

In your own package:

```toml
# pyproject.toml
[project.entry-points."strata.contracts"]
billing = "billing_contracts:CONTRACTS"
```

```python
# billing_contracts/__init__.py
CONTRACTS = (InvoiceV1,)
```

`strata contracts list` now shows `billing.invoice@v1`, the loader creates
`raw.billing__invoice_v1` on first load, and `strata contracts lock` adds it
to the lock. Add staging models for it under `transform/models/staging/billing/`.

For a complete, runnable domain package (three contracts, producers and
queries) see [`examples/food_delivery`](../examples/food_delivery).

## A new engine

Implement `strata.engine.base.WarehouseAdapter` (seven methods) and a
`Dialect` (type names, placeholder, JSON adaptation):

```python
class ClickHouseDialect(Dialect):
    name = "clickhouse"
    param = "%(p)s"
    types = {...}
    reported = {...}


class ClickHouseAdapter(WarehouseAdapter):
    name = "clickhouse"
    dialect = ClickHouseDialect()

    @classmethod
    def from_url(cls, url): ...
    def execute(self, sql, params=()): ...
    def executemany(self, sql, rows): ...
    def query(self, sql, params=()): ...
    def transaction(self): ...
    def close(self): ...
```

```toml
[project.entry-points."strata.engines"]
clickhouse = "strata_clickhouse:ClickHouseAdapter"
```

Then run the shared engine suite against it: `tests/engine/test_contract.py`
and the loader tests are parametrised by the `warehouse` fixture in
`tests/conftest.py` - add your URL there. For dbt, add
`clickhouse__json_array_first` and friends to `transform/macros/cross_dialect.sql`.

## A new storage backend

Implement `strata.storage.base.Storage`: `from_uri`, `uri`, `put` (atomic),
`get`, `exists`, `list` (sorted). Register under `strata.storage` with the URI
scheme as the name, e.g. `gs = "strata_gcs:GCSStorage"`, and
`open_storage("gs://bucket/prefix")` resolves to it.

## Rules for plugins

- A plugin that fails to import raises `PluginLoadError` naming the plugin -
  it never silently disappears from the registry.
- Two plugins registering the same `name@vN` is an error, not "last wins".
- Discovery is sorted by entry-point name, so results are deterministic.
