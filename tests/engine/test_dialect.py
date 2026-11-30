import pytest

from strata.contracts.types import LogicalType as T
from strata.engine.dialect import DUCKDB, POSTGRES, PhysicalColumn

COLUMNS = [PhysicalColumn("id", T.STRING, False), PhysicalColumn("tags", T.STRING_LIST)]


def test_every_logical_type_is_mapped_in_every_dialect():
    for dialect in (DUCKDB, POSTGRES):
        assert set(dialect.types) == set(T)
        assert set(dialect.reported) == set(T)


def test_create_table_ddl():
    ddl = DUCKDB.create_table("raw", "t", COLUMNS, primary_key=["id"])
    assert ddl == (
        'CREATE TABLE IF NOT EXISTS "raw"."t" (\n'
        '    "id" VARCHAR NOT NULL,\n'
        '    "tags" JSON,\n'
        '    PRIMARY KEY ("id")\n'
        ")"
    )
    assert '"tags" JSONB' in POSTGRES.create_table("raw", "t", COLUMNS)


def test_identifiers_are_quoted_safely():
    assert DUCKDB.quote('we"ird') == '"we""ird"'


def test_only_nullable_columns_can_be_added():
    assert "ADD COLUMN" in DUCKDB.add_column("raw", "t", PhysicalColumn("x", T.INTEGER))
    with pytest.raises(ValueError, match="only nullable"):
        DUCKDB.add_column("raw", "t", PhysicalColumn("x", T.INTEGER, nullable=False))


def test_insert_uses_dialect_placeholders():
    assert DUCKDB.insert("raw", "t", ["a", "b"]).endswith("VALUES (?, ?)")
    assert POSTGRES.insert("raw", "t", ["a", "b"]).endswith("VALUES (%s, %s)")


def test_reported_type_matching_is_case_insensitive():
    assert DUCKDB.matches(T.TIMESTAMP, "TIMESTAMP WITH TIME ZONE")
    assert not DUCKDB.matches(T.TIMESTAMP, "TIMESTAMP")
    assert POSTGRES.matches(T.FLOAT, "double precision")


def test_json_values_are_serialised_for_duckdb():
    assert DUCKDB.adapt(["b", "a"], T.STRING_LIST) == '["b", "a"]'
    assert DUCKDB.adapt(None, T.JSON) is None
    assert DUCKDB.adapt(3, T.INTEGER) == 3
