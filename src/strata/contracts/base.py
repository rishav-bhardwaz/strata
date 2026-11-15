"""The contract base class.

A data contract is a pydantic model plus a `ContractSpec`: a dotted name, an
integer version, the business key, the event-time column and the fields that
are *volatile* (they change on every observation without the fact changing,
such as `scraped_at`). Volatile fields are excluded from the record hash so
the warehouse can tell "seen again" apart from "changed".

Contracts are immutable once published - see `strata.contracts.lock`.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any, ClassVar, Self

from pydantic import BaseModel, ConfigDict

from strata.contracts.types import LogicalType, resolve
from strata.errors import ContractDefinitionError

_NAME = re.compile(r"^[a-z][a-z0-9_]*\.[a-z][a-z0-9_]*$")


@dataclass(frozen=True)
class Column:
    name: str
    type: LogicalType
    nullable: bool
    description: str | None = None


@dataclass(frozen=True)
class ContractSpec:
    name: str
    version: int
    key: tuple[str, ...]
    description: str = ""
    owner: str = "unowned"
    event_time: str | None = None
    volatile: tuple[str, ...] = field(default=())

    def __post_init__(self) -> None:
        if not _NAME.match(self.name):
            raise ContractDefinitionError(
                f"contract name '{self.name}' must look like '<domain>.<entity>' in snake_case"
            )
        if self.version < 1:
            raise ContractDefinitionError(f"{self.name}: version must be >= 1")
        if not self.key:
            raise ContractDefinitionError(f"{self.name}: a contract needs a business key")

    @property
    def domain(self) -> str:
        return self.name.split(".", 1)[0]

    @property
    def qualified(self) -> str:
        return f"{self.name}@v{self.version}"

    @property
    def table(self) -> str:
        return f"{self.name.replace('.', '__')}_v{self.version}"


class Contract(BaseModel):
    """Subclass this, annotate fields, and set `spec`."""

    model_config = ConfigDict(extra="forbid", frozen=True, str_strip_whitespace=True)

    spec: ClassVar[ContractSpec]
    _columns: ClassVar[tuple[Column, ...]] = ()

    @classmethod
    def __pydantic_init_subclass__(cls, **kwargs: Any) -> None:
        super().__pydantic_init_subclass__(**kwargs)
        if "spec" not in cls.__dict__:
            return  # an abstract intermediate base
        cls._columns = tuple(
            Column(
                name=name,
                type=resolve(info.annotation)[0],
                nullable=resolve(info.annotation)[1],
                description=info.description,
            )
            for name, info in cls.model_fields.items()
        )
        cls._check_spec()

    @classmethod
    def _check_spec(cls) -> None:
        spec = cls.spec
        by_name = {column.name: column for column in cls._columns}

        def known(field_name: str, role: str) -> Column:
            if field_name not in by_name:
                raise ContractDefinitionError(
                    f"{spec.qualified}: {role} field '{field_name}' is not a declared field"
                )
            return by_name[field_name]

        for key in spec.key:
            if known(key, "key").nullable:
                raise ContractDefinitionError(f"{spec.qualified}: key field '{key}' is nullable")
        if spec.event_time is not None:
            column = known(spec.event_time, "event_time")
            if column.type is not LogicalType.TIMESTAMP:
                raise ContractDefinitionError(
                    f"{spec.qualified}: event_time '{spec.event_time}' must be a timestamp"
                )
        for volatile in spec.volatile:
            known(volatile, "volatile")
            if volatile in spec.key:
                raise ContractDefinitionError(
                    f"{spec.qualified}: key field '{volatile}' cannot also be volatile"
                )

    @classmethod
    def columns(cls) -> tuple[Column, ...]:
        return cls._columns

    @classmethod
    def from_record(cls, record: Mapping[str, Any]) -> Self:
        return cls.model_validate(record)

    def to_record(self) -> dict[str, Any]:
        """JSON-safe dict: dates and datetimes become ISO strings."""
        return self.model_dump(mode="json")

    @classmethod
    def business_key(cls, record: Mapping[str, Any]) -> str:
        return "|".join(str(record[key]) for key in cls.spec.key)

    @classmethod
    def record_hash(cls, record: Mapping[str, Any]) -> str:
        """Content hash ignoring volatile fields: equal hashes mean nothing changed."""
        stable = {k: v for k, v in record.items() if k not in cls.spec.volatile}
        canonical = json.dumps(stable, sort_keys=True, separators=(",", ":"), default=str)
        return hashlib.sha256(canonical.encode()).hexdigest()
