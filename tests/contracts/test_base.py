import datetime as dt

import pytest
from pydantic import ValidationError

from strata.contracts.base import Contract, ContractSpec
from strata.contracts.types import LogicalType
from strata.errors import ContractDefinitionError

NOW = dt.datetime(2026, 12, 1, tzinfo=dt.UTC)


class Widget(Contract):
    spec = ContractSpec(
        name="test.widget",
        version=2,
        key=("widget_id",),
        event_time="seen_at",
        volatile=("seen_at",),
    )
    widget_id: str
    colour: str | None = None
    tags: list[str] = []
    seen_at: dt.datetime


def test_columns_are_derived_from_annotations():
    columns = {c.name: c for c in Widget.columns()}
    assert columns["widget_id"].type is LogicalType.STRING
    assert columns["colour"].nullable is True
    assert columns["tags"].type is LogicalType.STRING_LIST
    assert columns["seen_at"].type is LogicalType.TIMESTAMP


def test_spec_naming():
    assert Widget.spec.qualified == "test.widget@v2"
    assert Widget.spec.table == "test__widget_v2"
    assert Widget.spec.domain == "test"


def test_unknown_fields_are_rejected():
    with pytest.raises(ValidationError):
        Widget.from_record({"widget_id": "w", "seen_at": NOW, "surprise": 1})


def test_record_hash_ignores_volatile_fields():
    first = Widget(widget_id="w", seen_at=NOW).to_record()
    later = Widget(widget_id="w", seen_at=NOW + dt.timedelta(days=1)).to_record()
    changed = Widget(widget_id="w", colour="red", seen_at=NOW).to_record()
    assert Widget.record_hash(first) == Widget.record_hash(later)
    assert Widget.record_hash(first) != Widget.record_hash(changed)


def test_to_record_is_json_safe():
    record = Widget(widget_id="w", seen_at=NOW).to_record()
    assert record["seen_at"] == "2026-12-01T00:00:00Z"


@pytest.mark.parametrize(
    ("kwargs", "message"),
    [
        ({"name": "NoDot", "version": 1, "key": ("a",)}, "<domain>.<entity>"),
        ({"name": "x.y", "version": 0, "key": ("a",)}, "version"),
        ({"name": "x.y", "version": 1, "key": ()}, "business key"),
    ],
)
def test_spec_validation(kwargs, message):
    with pytest.raises(ContractDefinitionError, match=message):
        ContractSpec(**kwargs)


def test_nullable_key_is_rejected():
    with pytest.raises(ContractDefinitionError, match="nullable"):

        class Bad(Contract):
            spec = ContractSpec(name="test.bad", version=1, key=("a",))
            a: str | None = None


def test_unknown_key_is_rejected():
    with pytest.raises(ContractDefinitionError, match="not a declared field"):

        class Bad(Contract):
            spec = ContractSpec(name="test.bad", version=1, key=("missing",))
            a: str


def test_event_time_must_be_timestamp():
    with pytest.raises(ContractDefinitionError, match="must be a timestamp"):

        class Bad(Contract):
            spec = ContractSpec(name="test.bad", version=1, key=("a",), event_time="a")
            a: str
