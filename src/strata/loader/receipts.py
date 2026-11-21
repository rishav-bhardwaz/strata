"""`meta.batch_receipts` - one row per batch the warehouse has decided on.

A receipt is written in the same transaction as the batch's rows, so "rows
present" and "receipt present" can never disagree. Rejected batches get a
receipt too: a poison batch is judged once, not on every load cycle.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Mapping
from enum import StrEnum
from typing import Any

from strata.contracts.types import LogicalType as T
from strata.engine.base import WarehouseAdapter
from strata.engine.dialect import PhysicalColumn

RECEIPTS_TABLE = "batch_receipts"


class ReceiptStatus(StrEnum):
    LOADED = "loaded"
    REJECTED = "rejected"


RECEIPT_COLUMNS = (
    PhysicalColumn("batch_id", T.STRING, nullable=False),
    PhysicalColumn("contract", T.STRING, nullable=False),
    PhysicalColumn("status", T.STRING, nullable=False),
    PhysicalColumn("record_count", T.INTEGER, nullable=False),
    PhysicalColumn("producer", T.STRING),
    PhysicalColumn("partition", T.JSON),
    PhysicalColumn("sequence", T.INTEGER),
    PhysicalColumn("object_uri", T.STRING),
    PhysicalColumn("detail", T.STRING),
    PhysicalColumn("loaded_at", T.TIMESTAMP, nullable=False),
)


class ReceiptStore:
    def __init__(self, adapter: WarehouseAdapter, schema: str = "meta") -> None:
        self.adapter = adapter
        self.schema = schema
        self._ready = False

    @property
    def table(self) -> str:
        return self.adapter.dialect.table(self.schema, RECEIPTS_TABLE)

    def ensure(self) -> None:
        if self._ready:
            return
        self.adapter.create_schema(self.schema)
        self.adapter.execute(
            self.adapter.dialect.create_table(
                self.schema, RECEIPTS_TABLE, RECEIPT_COLUMNS, primary_key=("batch_id",)
            )
        )
        self._ready = True

    def exists(self, batch_id: str) -> bool:
        self.ensure()
        p = self.adapter.dialect.param
        return bool(
            self.adapter.query(f"SELECT 1 FROM {self.table} WHERE batch_id = {p}", (batch_id,))
        )

    def known_object_uris(self) -> set[str]:
        self.ensure()
        sql = f"SELECT object_uri FROM {self.table} WHERE object_uri IS NOT NULL"
        return {str(uri) for uri in self.adapter.iter_column(sql)}

    def record(
        self,
        *,
        batch_id: str,
        contract: str,
        status: ReceiptStatus,
        record_count: int,
        loaded_at: dt.datetime,
        producer: str | None = None,
        partition: Mapping[str, Any] | None = None,
        sequence: int | None = None,
        object_uri: str | None = None,
        detail: str | None = None,
    ) -> None:
        self.ensure()
        values = {
            "batch_id": batch_id,
            "contract": contract,
            "status": status.value,
            "record_count": record_count,
            "producer": producer,
            "partition": dict(partition) if partition is not None else None,
            "sequence": sequence,
            "object_uri": object_uri,
            "detail": detail[:4000] if detail else None,
            "loaded_at": loaded_at,
        }
        dialect = self.adapter.dialect
        self.adapter.execute(
            dialect.insert(self.schema, RECEIPTS_TABLE, [c.name for c in RECEIPT_COLUMNS]),
            [dialect.adapt(values[c.name], c.type) for c in RECEIPT_COLUMNS],
        )

    def counts_by_batch(self, contract: str) -> dict[str, int]:
        self.ensure()
        p = self.adapter.dialect.param
        rows = self.adapter.query(
            f"SELECT batch_id, record_count FROM {self.table} WHERE contract = {p} AND status = {p}",
            (contract, ReceiptStatus.LOADED.value),
        )
        return {str(batch_id): int(count) for batch_id, count in rows}
