from __future__ import annotations

from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from typing import Any, Self
from urllib.parse import urlparse

from strata.engine.base import WarehouseAdapter
from strata.engine.dialect import DUCKDB, Dialect
from strata.errors import EngineError


class DuckDBAdapter(WarehouseAdapter):
    """`duckdb:///absolute/path.duckdb` or `duckdb:///:memory:`."""

    name = "duckdb"
    dialect: Dialect = DUCKDB

    def __init__(self, path: str = ":memory:") -> None:
        import duckdb

        self.path = path
        self._con = duckdb.connect(path)
        self._depth = 0

    @classmethod
    def from_url(cls, url: str) -> Self:
        parsed = urlparse(url)
        if parsed.scheme != "duckdb":
            raise EngineError(f"not a duckdb URL: {url!r}")
        path = parsed.path or ":memory:"
        if path in ("/:memory:", ":memory:"):
            path = ":memory:"
        return cls(path)

    def execute(self, sql: str, params: Sequence[Any] = ()) -> None:
        self._con.execute(sql, list(params))

    def executemany(self, sql: str, rows: Sequence[Sequence[Any]]) -> None:
        if rows:
            self._con.executemany(sql, [list(row) for row in rows])

    def query(self, sql: str, params: Sequence[Any] = ()) -> list[tuple[Any, ...]]:
        return self._con.execute(sql, list(params)).fetchall()

    @contextmanager
    def transaction(self) -> Iterator[None]:
        if self._depth:  # DuckDB has no savepoints; nested blocks join the outer one
            self._depth += 1
            try:
                yield
            finally:
                self._depth -= 1
            return
        self._con.begin()
        self._depth = 1
        try:
            yield
        except BaseException:
            self._con.rollback()
            raise
        else:
            self._con.commit()
        finally:
            self._depth = 0

    def close(self) -> None:
        self._con.close()
