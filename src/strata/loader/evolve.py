"""Plan and apply raw-table schema changes.

Raw tables mirror their contract plus a few system columns. When a contract
grows compatibly (a new nullable field - the only growth the lock allows),
the table gains the column. Anything the lock should have prevented - a type
change, a new required column on a populated table - stops the load instead
of being papered over.
"""

from __future__ import annotations

from dataclasses import dataclass

from strata.contracts.base import Contract
from strata.contracts.types import LogicalType as T
from strata.engine.base import WarehouseAdapter
from strata.engine.dialect import PhysicalColumn
from strata.errors import SchemaEvolutionError

SYSTEM_COLUMNS = (
    PhysicalColumn("_batch_id", T.STRING, nullable=False),
    PhysicalColumn("_record_hash", T.STRING, nullable=False),
    PhysicalColumn("_producer", T.STRING, nullable=False),
    PhysicalColumn("_loaded_at", T.TIMESTAMP, nullable=False),
)


def physical_columns(contract: type[Contract]) -> tuple[PhysicalColumn, ...]:
    declared = tuple(PhysicalColumn(c.name, c.type, c.nullable) for c in contract.columns())
    return declared + SYSTEM_COLUMNS


@dataclass(frozen=True)
class TablePlan:
    schema: str
    table: str
    columns: tuple[PhysicalColumn, ...]
    create: bool
    add: tuple[PhysicalColumn, ...] = ()

    @property
    def noop(self) -> bool:
        return not self.create and not self.add


def plan_table(adapter: WarehouseAdapter, schema: str, contract: type[Contract]) -> TablePlan:
    table = contract.spec.table
    desired = physical_columns(contract)
    existing = adapter.existing_columns(schema, table)
    if not existing:
        return TablePlan(schema, table, desired, create=True)

    problems = [
        f"'{c.name}' is {existing[c.name]} but the contract says {c.type.value}"
        for c in desired
        if c.name in existing and not adapter.dialect.matches(c.type, existing[c.name])
    ]
    missing = tuple(c for c in desired if c.name not in existing)
    problems += [
        f"'{c.name}' is required and cannot be added later" for c in missing if not c.nullable
    ]
    if problems:
        raise SchemaEvolutionError(
            f"{schema}.{table} cannot follow {contract.spec.qualified}: " + "; ".join(problems)
        )
    return TablePlan(schema, table, desired, create=False, add=missing)


def apply_plan(adapter: WarehouseAdapter, plan: TablePlan) -> None:
    if plan.create:
        adapter.create_schema(plan.schema)
        adapter.execute(adapter.dialect.create_table(plan.schema, plan.table, plan.columns))
        return
    for column in plan.add:
        adapter.execute(adapter.dialect.add_column(plan.schema, plan.table, column))
