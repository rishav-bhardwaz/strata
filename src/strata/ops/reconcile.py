"""Is the warehouse in sync with the landing zone? Measured, not assumed.

Three independent facts are compared:

* landing objects       - what producers delivered
* batch receipts        - what the loader decided
* raw rows per batch    - what actually landed in the table

and every disagreement becomes an issue:

    missing   an object with no receipt (not loaded yet, or the loader is stuck)
    partial   a receipt whose record count differs from the rows in raw
    orphan    raw rows whose batch has no LOADED receipt
    rejected  a batch the loader refused (a warning, not a sync failure)
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from enum import StrEnum

from strata.contracts.registry import ContractRegistry, default_registry
from strata.engine.base import WarehouseAdapter
from strata.loader.loader import BATCH_SUFFIX
from strata.loader.receipts import RECEIPTS_TABLE, ReceiptStatus, ReceiptStore
from strata.storage.base import Storage


class IssueKind(StrEnum):
    MISSING = "missing"
    PARTIAL = "partial"
    ORPHAN = "orphan"
    REJECTED = "rejected"


BLOCKING = frozenset({IssueKind.MISSING, IssueKind.PARTIAL, IssueKind.ORPHAN})


@dataclass(frozen=True)
class Issue:
    kind: IssueKind
    contract: str
    ref: str
    detail: str

    def __str__(self) -> str:
        return f"{self.kind.value:<9} {self.contract:<22} {self.ref}  {self.detail}"


@dataclass
class ReconcileReport:
    objects: int = 0
    receipts: int = 0
    issues: list[Issue] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not any(issue.kind in BLOCKING for issue in self.issues)


def reconcile(
    adapter: WarehouseAdapter,
    storage: Storage,
    *,
    registry: ContractRegistry | None = None,
    prefix: str = "landing/",
    raw_schema: str = "raw",
    meta_schema: str = "meta",
) -> ReconcileReport:
    registry = registry if registry is not None else default_registry()
    store = ReceiptStore(adapter, meta_schema)
    store.ensure()
    report = ReconcileReport()

    receipts = adapter.query(
        "SELECT batch_id, contract, status, record_count, object_uri, detail "
        f"FROM {adapter.dialect.table(meta_schema, RECEIPTS_TABLE)}"
    )
    report.receipts = len(receipts)
    by_uri = {str(row[4]): row for row in receipts if row[4]}
    loaded: dict[str, dict[str, int]] = defaultdict(dict)
    for batch_id, contract, status, count, uri, detail in receipts:
        if status == ReceiptStatus.LOADED:
            loaded[str(contract)][str(batch_id)] = int(count)
        else:
            report.issues.append(
                Issue(IssueKind.REJECTED, str(contract), str(uri or batch_id), str(detail))
            )

    for key in storage.list(prefix):
        if not key.endswith(BATCH_SUFFIX):
            continue
        report.objects += 1
        uri = storage.object_uri(key)
        if uri not in by_uri:
            report.issues.append(Issue(IssueKind.MISSING, "?", uri, "no receipt"))

    for contract in registry:
        qualified, table = contract.spec.qualified, contract.spec.table
        expected = loaded.get(qualified, {})
        if not adapter.existing_columns(raw_schema, table):
            actual: dict[str, int] = {}
        else:
            actual = {
                str(batch_id): int(count)
                for batch_id, count in adapter.query(
                    f"SELECT _batch_id, count(*) FROM {adapter.dialect.table(raw_schema, table)} "
                    "GROUP BY _batch_id"
                )
            }
        for batch_id, count in sorted(expected.items()):
            got = actual.get(batch_id, 0)
            if got != count:
                report.issues.append(
                    Issue(
                        IssueKind.PARTIAL,
                        qualified,
                        batch_id,
                        f"receipt says {count}, raw has {got}",
                    )
                )
        for batch_id in sorted(set(actual) - set(expected)):
            report.issues.append(
                Issue(IssueKind.ORPHAN, qualified, batch_id, f"{actual[batch_id]} rows, no receipt")
            )

    return report
