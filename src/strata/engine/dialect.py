"""Logical-to-physical type mapping and DDL rendering, one class per engine.

The rest of strata speaks `LogicalType`; a dialect is the only place that
knows an engine's spelling of it. Lists and free-form JSON are both stored as
JSON so dbt models can treat them uniformly (see `transform/macros/json.sql`).
"""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any, ClassVar

from strata.contracts.types import LogicalType as T


@dataclass(frozen=True)
class PhysicalColumn:
    name: str
    type: T
    nullable: bool = True


class Dialect:
    name: ClassVar[str]
    param: ClassVar[str]
    types: ClassVar[Mapping[T, str]]
    # How information_schema reports each type back, lower-cased.
    reported: ClassVar[Mapping[T, frozenset[str]]]

    def quote(self, identifier: str) -> str:
        return '"' + identifier.replace('"', '""') + '"'

    def table(self, schema: str, table: str) -> str:
        return f"{self.quote(schema)}.{self.quote(table)}"

    def column_ddl(self, column: PhysicalColumn) -> str:
        null = "" if column.nullable else " NOT NULL"
        return f"{self.quote(column.name)} {self.types[column.type]}{null}"

    def create_table(
        self,
        schema: str,
        table: str,
        columns: Sequence[PhysicalColumn],
        primary_key: Sequence[str] = (),
    ) -> str:
        parts = [self.column_ddl(column) for column in columns]
        if primary_key:
            parts.append(f"PRIMARY KEY ({', '.join(self.quote(k) for k in primary_key)})")
        body = ",\n    ".join(parts)
        return f"CREATE TABLE IF NOT EXISTS {self.table(schema, table)} (\n    {body}\n)"

    def add_column(self, schema: str, table: str, column: PhysicalColumn) -> str:
        if not column.nullable:
            raise ValueError("only nullable columns can be added to an existing table")
        return f"ALTER TABLE {self.table(schema, table)} ADD COLUMN {self.column_ddl(column)}"

    def insert(self, schema: str, table: str, columns: Sequence[str]) -> str:
        names = ", ".join(self.quote(c) for c in columns)
        params = ", ".join([self.param] * len(columns))
        return f"INSERT INTO {self.table(schema, table)} ({names}) VALUES ({params})"

    def matches(self, logical: T, reported: str) -> bool:
        return reported.strip().lower() in self.reported[logical]

    def adapt(self, value: Any, logical: T) -> Any:
        """Turn a validated Python value into what the driver expects."""
        if value is None:
            return None
        if logical in (T.JSON, T.STRING_LIST):
            return json.dumps(value, ensure_ascii=False, sort_keys=True)
        return value


class DuckDBDialect(Dialect):
    name = "duckdb"
    param = "?"
    types = {
        T.STRING: "VARCHAR",
        T.INTEGER: "BIGINT",
        T.FLOAT: "DOUBLE",
        T.BOOLEAN: "BOOLEAN",
        T.DATE: "DATE",
        T.TIMESTAMP: "TIMESTAMPTZ",
        T.JSON: "JSON",
        T.STRING_LIST: "JSON",
    }
    reported = {
        T.STRING: frozenset({"varchar"}),
        T.INTEGER: frozenset({"bigint"}),
        T.FLOAT: frozenset({"double"}),
        T.BOOLEAN: frozenset({"boolean"}),
        T.DATE: frozenset({"date"}),
        T.TIMESTAMP: frozenset({"timestamp with time zone"}),
        T.JSON: frozenset({"json"}),
        T.STRING_LIST: frozenset({"json"}),
    }


class PostgresDialect(Dialect):
    name = "postgres"
    param = "%s"
    types = {
        T.STRING: "TEXT",
        T.INTEGER: "BIGINT",
        T.FLOAT: "DOUBLE PRECISION",
        T.BOOLEAN: "BOOLEAN",
        T.DATE: "DATE",
        T.TIMESTAMP: "TIMESTAMPTZ",
        T.JSON: "JSONB",
        T.STRING_LIST: "JSONB",
    }
    reported = {
        T.STRING: frozenset({"text"}),
        T.INTEGER: frozenset({"bigint"}),
        T.FLOAT: frozenset({"double precision"}),
        T.BOOLEAN: frozenset({"boolean"}),
        T.DATE: frozenset({"date"}),
        T.TIMESTAMP: frozenset({"timestamp with time zone"}),
        T.JSON: frozenset({"jsonb"}),
        T.STRING_LIST: frozenset({"jsonb"}),
    }

    def adapt(self, value: Any, logical: T) -> Any:
        if value is not None and logical in (T.JSON, T.STRING_LIST):
            from psycopg.types.json import Jsonb

            return Jsonb(value)
        return value


DUCKDB = DuckDBDialect()
POSTGRES = PostgresDialect()
