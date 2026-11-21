"""The warehouse adapter interface.

An adapter is a thin, synchronous wrapper over one engine's driver. Engines
differ in placeholders, transactions and type names; everything else in
strata (the loader, reconciliation, index publishing) is written once
against this interface.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Iterator, Sequence
from contextlib import AbstractContextManager
from typing import Any, ClassVar, Self

from strata.engine.dialect import Dialect


class WarehouseAdapter(ABC):
    name: ClassVar[str]
    dialect: ClassVar[Dialect]

    @classmethod
    @abstractmethod
    def from_url(cls, url: str) -> Self: ...

    @abstractmethod
    def execute(self, sql: str, params: Sequence[Any] = ()) -> None: ...

    @abstractmethod
    def executemany(self, sql: str, rows: Sequence[Sequence[Any]]) -> None: ...

    @abstractmethod
    def query(self, sql: str, params: Sequence[Any] = ()) -> list[tuple[Any, ...]]: ...

    @abstractmethod
    def transaction(self) -> AbstractContextManager[None]:
        """All statements inside commit together or not at all."""

    @abstractmethod
    def close(self) -> None: ...

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    def create_schema(self, schema: str) -> None:
        self.execute(f"CREATE SCHEMA IF NOT EXISTS {self.dialect.quote(schema)}")

    def existing_columns(self, schema: str, table: str) -> dict[str, str]:
        """`{column: reported_type}`, empty when the table does not exist."""
        p = self.dialect.param
        rows = self.query(
            "SELECT column_name, data_type FROM information_schema.columns "
            f"WHERE table_schema = {p} AND table_name = {p} ORDER BY ordinal_position",
            (schema, table),
        )
        return {str(name): str(data_type) for name, data_type in rows}

    def scalar(self, sql: str, params: Sequence[Any] = ()) -> Any:
        rows = self.query(sql, params)
        return rows[0][0] if rows else None

    def iter_column(self, sql: str, params: Sequence[Any] = ()) -> Iterator[Any]:
        for row in self.query(sql, params):
            yield row[0]
