"""Behaviour every engine adapter must share. Runs once per configured engine."""

import pytest

from strata.engine import connect
from strata.errors import EngineError


def test_round_trip(warehouse):
    p = warehouse.dialect.param
    warehouse.create_schema("scratch")
    warehouse.execute("CREATE TABLE scratch.t (id TEXT, n BIGINT)")
    warehouse.executemany(f"INSERT INTO scratch.t VALUES ({p}, {p})", [("a", 1), ("b", 2)])
    assert warehouse.query("SELECT id, n FROM scratch.t ORDER BY id") == [("a", 1), ("b", 2)]


def test_rollback(warehouse):
    warehouse.create_schema("scratch")
    warehouse.execute("CREATE TABLE scratch.r (n BIGINT)")
    with pytest.raises(ZeroDivisionError), warehouse.transaction():
        warehouse.execute("INSERT INTO scratch.r VALUES (1)")
        raise ZeroDivisionError("rollback")
    assert warehouse.scalar("SELECT count(*) FROM scratch.r") == 0


@pytest.mark.parametrize("url", ["nope://x", "no-scheme"])
def test_unknown_engines(url):
    with pytest.raises(EngineError):
        connect(url)
