import datetime as dt
from enum import StrEnum
from typing import Any, Literal

import pytest

from strata.contracts.types import LogicalType, resolve
from strata.errors import ContractDefinitionError


class Colour(StrEnum):
    RED = "red"


@pytest.mark.parametrize(
    ("annotation", "expected"),
    [
        (str, (LogicalType.STRING, False)),
        (int, (LogicalType.INTEGER, False)),
        (bool, (LogicalType.BOOLEAN, False)),
        (float | None, (LogicalType.FLOAT, True)),
        (dt.date, (LogicalType.DATE, False)),
        (dt.datetime | None, (LogicalType.TIMESTAMP, True)),
        (list[str], (LogicalType.STRING_LIST, False)),
        (list[int], (LogicalType.JSON, False)),
        (dict[str, Any], (LogicalType.JSON, False)),
        (Literal["a", "b"] | None, (LogicalType.STRING, True)),
        (Colour, (LogicalType.STRING, False)),
    ],
)
def test_resolves_annotations(annotation, expected):
    assert resolve(annotation) == expected


def test_bool_is_not_mistaken_for_integer():
    assert resolve(bool)[0] is LogicalType.BOOLEAN


def test_datetime_is_not_mistaken_for_date():
    assert resolve(dt.datetime)[0] is LogicalType.TIMESTAMP


def test_rejects_multi_type_union():
    with pytest.raises(ContractDefinitionError):
        resolve(int | str)


def test_rejects_mixed_literal():
    with pytest.raises(ContractDefinitionError):
        resolve(Literal["a", 1])
