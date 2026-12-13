"""Landing zone -> raw, exactly once per batch.

For each batch the loader:

1. skips it if a receipt already exists (at-least-once delivery, exactly-once effect),
2. re-validates every record against the contract (the warehouse never trusts
   a producer's validation) and re-computes every record hash,
3. evolves the raw table if the contract grew,
4. inserts the rows and the receipt in one transaction.

A batch that fails 1-2 is rejected as a whole and receipted, so it is judged
once. Raw tables are append-only; deduplication and "latest version" are the
staging layer's job (see `transform/`).
"""

from __future__ import annotations

import datetime as dt
import hashlib
from collections.abc import Callable
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any

from pydantic import ValidationError

from strata.contracts.base import Contract
from strata.contracts.registry import ContractRegistry, default_registry
from strata.engine.base import WarehouseAdapter
from strata.errors import UnknownContractError
from strata.loader.evolve import apply_plan, plan_table
from strata.loader.receipts import ReceiptStatus, ReceiptStore
from strata.sdk.envelope import Batch
from strata.storage.base import Storage

BATCH_SUFFIX = ".json.gz"


class LoadStatus(StrEnum):
    LOADED = "loaded"
    DUPLICATE = "duplicate"
    REJECTED = "rejected"


@dataclass(frozen=True)
class LoadResult:
    batch_id: str
    contract: str
    status: LoadStatus
    rows: int = 0
    detail: str | None = None
    object_uri: str | None = None


@dataclass
class LoadReport:
    results: list[LoadResult] = field(default_factory=list)

    def _count(self, status: LoadStatus) -> int:
        return sum(1 for r in self.results if r.status is status)

    @property
    def loaded(self) -> int:
        return self._count(LoadStatus.LOADED)

    @property
    def duplicates(self) -> int:
        return self._count(LoadStatus.DUPLICATE)

    @property
    def rejected(self) -> int:
        return self._count(LoadStatus.REJECTED)

    @property
    def rows(self) -> int:
        return sum(r.rows for r in self.results if r.status is LoadStatus.LOADED)

    def summary(self) -> str:
        return (
            f"{self.loaded} loaded ({self.rows} rows), {self.duplicates} duplicate, "
            f"{self.rejected} rejected"
        )


def _utcnow() -> dt.datetime:
    return dt.datetime.now(dt.UTC)


class Loader:
    def __init__(
        self,
        adapter: WarehouseAdapter,
        registry: ContractRegistry | None = None,
        *,
        raw_schema: str = "raw",
        meta_schema: str = "meta",
        clock: Callable[[], dt.datetime] = _utcnow,
    ) -> None:
        self.adapter = adapter
        self.registry = registry if registry is not None else default_registry()
        self.raw_schema = raw_schema
        self.receipts = ReceiptStore(adapter, meta_schema)
        self.clock = clock
        self._ready_tables: set[str] = set()

    def load_batch(self, batch: Batch, *, object_uri: str | None = None) -> LoadResult:
        if self.receipts.exists(batch.batch_id):
            return LoadResult(
                batch.batch_id, batch.contract, LoadStatus.DUPLICATE, object_uri=object_uri
            )

        try:
            contract = self.registry.resolve(batch.contract)
            models = self._validate(contract, batch)
        except (UnknownContractError, _BatchRejected) as error:
            return self._reject(batch, str(error), object_uri)

        self._ensure_table(contract)
        loaded_at = self.clock()
        rows = [
            self._row(contract, model, batch, h, loaded_at)
            for model, h in zip(models, batch.record_hashes, strict=True)
        ]
        columns = [c.name for c in contract.columns()] + [
            "_batch_id",
            "_record_hash",
            "_producer",
            "_loaded_at",
        ]
        dialect = self.adapter.dialect

        try:
            with self.adapter.transaction():
                self.adapter.executemany(
                    dialect.insert(self.raw_schema, contract.spec.table, columns), rows
                )
                self._receipt(batch, ReceiptStatus.LOADED, loaded_at, object_uri)
        except Exception:
            if self.receipts.exists(batch.batch_id):  # a concurrent loader won the race
                return LoadResult(
                    batch.batch_id, batch.contract, LoadStatus.DUPLICATE, object_uri=object_uri
                )
            raise
        return LoadResult(
            batch.batch_id, batch.contract, LoadStatus.LOADED, len(rows), object_uri=object_uri
        )

    def ensure_tables(self) -> None:
        """Create (or evolve) the raw table of every registered contract.

        Downstream models select from every contract's table; a contract that has
        not received its first batch yet must still exist - empty - or the
        transform layer fails on a brand-new warehouse.
        """
        for contract in self.registry:
            self._ensure_table(contract)

    def load_storage(self, storage: Storage, prefix: str = "landing/") -> LoadReport:
        self.ensure_tables()
        report = LoadReport()
        seen = self.receipts.known_object_uris()
        for key in storage.list(prefix):
            if not key.endswith(BATCH_SUFFIX):
                continue
            uri = storage.object_uri(key)
            if uri in seen:
                continue  # already judged: skip without downloading
            try:
                batch = Batch.decode(storage.get(key))
            except Exception as error:
                report.results.append(self._reject_unreadable(uri, error))
                continue
            report.results.append(self.load_batch(batch, object_uri=uri))
        return report

    def _validate(self, contract: type[Contract], batch: Batch) -> list[Contract]:
        models: list[Contract] = []
        problems: list[str] = []
        for index, (record, expected) in enumerate(
            zip(batch.records, batch.record_hashes, strict=True)
        ):
            try:
                model = contract.model_validate(record)
            except ValidationError as error:
                problems.append(f"record {index}: {error.error_count()} validation error(s)")
                continue
            if contract.record_hash(model.to_record()) != expected:
                problems.append(f"record {index}: hash does not match its content")
            models.append(model)
        if problems:
            more = f" (+{len(problems) - 5} more)" if len(problems) > 5 else ""
            raise _BatchRejected("; ".join(problems[:5]) + more)
        return models

    def _ensure_table(self, contract: type[Contract]) -> None:
        if contract.spec.qualified in self._ready_tables:
            return
        plan = plan_table(self.adapter, self.raw_schema, contract)
        if not plan.noop:
            apply_plan(self.adapter, plan)
        self._ready_tables.add(contract.spec.qualified)

    def _row(
        self,
        contract: type[Contract],
        model: Contract,
        batch: Batch,
        record_hash: str,
        loaded_at: dt.datetime,
    ) -> list[Any]:
        dialect = self.adapter.dialect
        values = [dialect.adapt(getattr(model, c.name), c.type) for c in contract.columns()]
        producer = f"{batch.producer.name}/{batch.producer.version}"
        return [*values, batch.batch_id, record_hash, producer, loaded_at]

    def _receipt(
        self,
        batch: Batch,
        status: ReceiptStatus,
        at: dt.datetime,
        uri: str | None,
        detail: str | None = None,
    ) -> None:
        self.receipts.record(
            batch_id=batch.batch_id,
            contract=batch.contract,
            status=status,
            record_count=len(batch.records),
            loaded_at=at,
            producer=f"{batch.producer.name}/{batch.producer.version}",
            partition=batch.partition,
            sequence=batch.sequence,
            object_uri=uri,
            detail=detail,
        )

    def _reject(self, batch: Batch, detail: str, uri: str | None) -> LoadResult:
        self._receipt(batch, ReceiptStatus.REJECTED, self.clock(), uri, detail)
        return LoadResult(
            batch.batch_id, batch.contract, LoadStatus.REJECTED, detail=detail, object_uri=uri
        )

    def _reject_unreadable(self, uri: str, error: Exception) -> LoadResult:
        batch_id = "unreadable-" + hashlib.sha256(uri.encode()).hexdigest()[:29]
        detail = f"unreadable batch object: {type(error).__name__}: {error}"
        self.receipts.record(
            batch_id=batch_id,
            contract="?",
            status=ReceiptStatus.REJECTED,
            record_count=0,
            loaded_at=self.clock(),
            object_uri=uri,
            detail=detail,
        )
        return LoadResult(batch_id, "?", LoadStatus.REJECTED, detail=detail, object_uri=uri)


class _BatchRejected(Exception):
    pass
