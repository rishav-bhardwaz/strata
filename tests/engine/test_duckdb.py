import pytest

from strata.engine.duckdb import DuckDBAdapter
from strata.errors import EngineError


@pytest.fixture
def db():
    with DuckDBAdapter() as adapter:
        yield adapter


def test_from_url_variants(tmp_path):
    assert DuckDBAdapter.from_url("duckdb:///:memory:").path == ":memory:"
    path = tmp_path / "w.duckdb"
    assert DuckDBAdapter.from_url(f"duckdb://{path}").path == str(path)
    with pytest.raises(EngineError):
        DuckDBAdapter.from_url("postgresql://x")


def test_existing_columns_reports_types(db):
    db.create_schema("raw")
    db.execute('CREATE TABLE raw.t (id VARCHAR, n BIGINT, ts TIMESTAMPTZ)')
    assert db.existing_columns("raw", "t") == {
        "id": "VARCHAR",
        "n": "BIGINT",
        "ts": "TIMESTAMP WITH TIME ZONE",
    }
    assert db.existing_columns("raw", "missing") == {}


def test_transaction_rolls_back_on_error(db):
    db.execute("CREATE TABLE t (n INTEGER)")
    with pytest.raises(RuntimeError), db.transaction():
        db.execute("INSERT INTO t VALUES (1)")
        raise RuntimeError("boom")
    assert db.scalar("SELECT count(*) FROM t") == 0


def test_nested_transactions_join_the_outer_one(db):
    db.execute("CREATE TABLE t (n INTEGER)")
    with db.transaction():
        db.execute("INSERT INTO t VALUES (1)")
        with db.transaction():
            db.execute("INSERT INTO t VALUES (2)")
    assert db.scalar("SELECT count(*) FROM t") == 2


def test_executemany_and_iter_column(db):
    db.execute("CREATE TABLE t (n INTEGER)")
    db.executemany("INSERT INTO t VALUES (?)", [(1,), (2,), (3,)])
    db.executemany("INSERT INTO t VALUES (?)", [])
    assert sorted(db.iter_column("SELECT n FROM t")) == [1, 2, 3]
