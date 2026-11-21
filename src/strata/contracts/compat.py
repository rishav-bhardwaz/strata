"""Schema compatibility between two snapshots of the same contract version.

The rule is the one that keeps every consumer working: within a published
version, a contract may only *grow* by nullable fields. Anything else - a
removed field, a changed type, a tightened nullability, a different key - is
breaking and needs a new version.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any

from strata.contracts.base import Contract
from strata.contracts.types import LogicalType


@dataclass(frozen=True)
class ColumnSnapshot:
    type: LogicalType
    nullable: bool


@dataclass(frozen=True)
class ContractSnapshot:
    name: str
    version: int
    key: tuple[str, ...]
    event_time: str | None
    columns: dict[str, ColumnSnapshot] = field(hash=False)

    @property
    def qualified(self) -> str:
        return f"{self.name}@v{self.version}"

    @classmethod
    def of(cls, contract: type[Contract]) -> ContractSnapshot:
        spec = contract.spec
        return cls(
            name=spec.name,
            version=spec.version,
            key=spec.key,
            event_time=spec.event_time,
            columns={c.name: ColumnSnapshot(c.type, c.nullable) for c in contract.columns()},
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "version": self.version,
            "key": list(self.key),
            "event_time": self.event_time,
            "columns": {
                name: {"type": col.type.value, "nullable": col.nullable}
                for name, col in self.columns.items()
            },
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ContractSnapshot:
        return cls(
            name=data["name"],
            version=int(data["version"]),
            key=tuple(data["key"]),
            event_time=data.get("event_time"),
            columns={
                name: ColumnSnapshot(LogicalType(col["type"]), bool(col["nullable"]))
                for name, col in data["columns"].items()
            },
        )


class ChangeKind(StrEnum):
    FIELD_ADDED_NULLABLE = "field_added_nullable"
    FIELD_ADDED_REQUIRED = "field_added_required"
    FIELD_REMOVED = "field_removed"
    TYPE_CHANGED = "type_changed"
    NULLABILITY_TIGHTENED = "nullability_tightened"
    NULLABILITY_RELAXED = "nullability_relaxed"
    KEY_CHANGED = "key_changed"
    EVENT_TIME_CHANGED = "event_time_changed"


BREAKING = frozenset(
    {
        ChangeKind.FIELD_ADDED_REQUIRED,
        ChangeKind.FIELD_REMOVED,
        ChangeKind.TYPE_CHANGED,
        ChangeKind.NULLABILITY_TIGHTENED,
        ChangeKind.KEY_CHANGED,
        ChangeKind.EVENT_TIME_CHANGED,
    }
)


@dataclass(frozen=True)
class Change:
    kind: ChangeKind
    field: str | None
    detail: str

    @property
    def breaking(self) -> bool:
        return self.kind in BREAKING

    def __str__(self) -> str:
        marker = "BREAKING" if self.breaking else "ok"
        target = f" '{self.field}'" if self.field else ""
        return f"[{marker}] {self.kind.value}{target}: {self.detail}"


@dataclass(frozen=True)
class CompatReport:
    old: ContractSnapshot
    new: ContractSnapshot
    changes: tuple[Change, ...]

    @property
    def compatible(self) -> bool:
        return not any(change.breaking for change in self.changes)

    @property
    def breaking(self) -> tuple[Change, ...]:
        return tuple(change for change in self.changes if change.breaking)


def diff(old: ContractSnapshot, new: ContractSnapshot) -> CompatReport:
    changes: list[Change] = []

    if old.key != new.key:
        changes.append(Change(ChangeKind.KEY_CHANGED, None, f"{old.key} -> {new.key}"))
    if old.event_time != new.event_time:
        changes.append(
            Change(ChangeKind.EVENT_TIME_CHANGED, None, f"{old.event_time} -> {new.event_time}")
        )

    for name, before in old.columns.items():
        after = new.columns.get(name)
        if after is None:
            changes.append(Change(ChangeKind.FIELD_REMOVED, name, f"was {before.type.value}"))
            continue
        if before.type != after.type:
            changes.append(
                Change(ChangeKind.TYPE_CHANGED, name, f"{before.type.value} -> {after.type.value}")
            )
        if before.nullable and not after.nullable:
            changes.append(Change(ChangeKind.NULLABILITY_TIGHTENED, name, "nullable -> required"))
        elif not before.nullable and after.nullable:
            changes.append(Change(ChangeKind.NULLABILITY_RELAXED, name, "required -> nullable"))

    for name, after in new.columns.items():
        if name in old.columns:
            continue
        kind = (
            ChangeKind.FIELD_ADDED_NULLABLE if after.nullable else ChangeKind.FIELD_ADDED_REQUIRED
        )
        changes.append(Change(kind, name, after.type.value))

    return CompatReport(old=old, new=new, changes=tuple(changes))
