from __future__ import annotations

from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from typing import Any, Self
from urllib.parse import urlparse

from strata.engine.base import WarehouseAdapter
from strata.engine.dialect import POSTGRES, Dialect
from strata.errors import EngineError


class PostgresAdapter(WarehouseAdapter):
    """`postgresql://user:pass@host:5432/db` (also `postgres://`)."""

    name = "postgresql"
    dialect: Dialect = POSTGRES

    def __init__(self, dsn: str) -> None:
        import psycopg

        self._conn = psycopg.connect(dsn, autocommit=True)

    @classmethod
    def from_url(cls, url: str) -> Self:
        if urlparse(url).scheme not in ("postgresql", "postgres"):
            raise EngineError(f"not a postgres URL: {url!r}")
        return cls(url)

    def execute(self, sql: str, params: Sequence[Any] = ()) -> None:
        with self._conn.cursor() as cursor:
            cursor.execute(sql, list(params))  # type: ignore[arg-type]

    def executemany(self, sql: str, rows: Sequence[Sequence[Any]]) -> None:
        if not rows:
            return
        with self._conn.cursor() as cursor:
            cursor.executemany(sql, [list(row) for row in rows])  # type: ignore[arg-type]

    def query(self, sql: str, params: Sequence[Any] = ()) -> list[tuple[Any, ...]]:
        with self._conn.cursor() as cursor:
            cursor.execute(sql, list(params))  # type: ignore[arg-type]
            return list(cursor.fetchall())

    @contextmanager
    def transaction(self) -> Iterator[None]:
        # psycopg turns nested blocks into savepoints.
        with self._conn.transaction():
            yield

    def close(self) -> None:
        self._conn.close()
