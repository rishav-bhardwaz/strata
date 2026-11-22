"""Publish each contract's key index to storage for producers to read.

Run after every load. A producer that downloads a stale index only does a
little more work than necessary (it re-fetches details for keys loaded since)
- never less - so staleness is safe.
"""

from __future__ import annotations

from dataclasses import dataclass

from strata.contracts.base import Contract
from strata.engine.base import WarehouseAdapter
from strata.sdk.keyindex import KeyIndex
from strata.storage.base import Storage


@dataclass(frozen=True)
class PublishedIndex:
    contract: str
    keys: int
    uri: str


def build_key_index(
    adapter: WarehouseAdapter, contract: type[Contract], raw_schema: str = "raw"
) -> KeyIndex:
    table = contract.spec.table
    if not adapter.existing_columns(raw_schema, table):
        return KeyIndex()
    dialect = adapter.dialect
    columns = ", ".join(dialect.quote(k) for k in contract.spec.key)
    rows = adapter.query(f"SELECT DISTINCT {columns} FROM {dialect.table(raw_schema, table)}")
    return KeyIndex.from_keys("|".join(str(value) for value in row) for row in rows)


def publish_key_index(
    adapter: WarehouseAdapter,
    storage: Storage,
    contract: type[Contract],
    raw_schema: str = "raw",
) -> PublishedIndex:
    index = build_key_index(adapter, contract, raw_schema)
    uri = storage.put(KeyIndex.object_key(contract), index.dumps())
    return PublishedIndex(contract.spec.qualified, len(index), uri)
