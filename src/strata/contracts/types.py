"""Logical column types.

A contract is written as an ordinary annotated model; this module maps each
Python annotation to a small, engine-neutral set of logical types. Engines map
logical types to physical ones (see `strata.engine.dialect`), so a contract
never mentions VARCHAR or JSONB.
"""

from __future__ import annotations

import datetime as dt
import types
from enum import Enum, StrEnum
from typing import Annotated, Any, Literal, Union, get_args, get_origin

from strata.errors import ContractDefinitionError


class LogicalType(StrEnum):
    STRING = "string"
    INTEGER = "integer"
    FLOAT = "float"
    BOOLEAN = "boolean"
    DATE = "date"
    TIMESTAMP = "timestamp"
    JSON = "json"
    STRING_LIST = "string_list"


# Exact-type lookup on purpose: bool is an int subclass and datetime is a date
# subclass, and an isinstance chain would get both wrong.
_SCALARS: dict[Any, LogicalType] = {
    str: LogicalType.STRING,
    int: LogicalType.INTEGER,
    float: LogicalType.FLOAT,
    bool: LogicalType.BOOLEAN,
    dt.date: LogicalType.DATE,
    dt.datetime: LogicalType.TIMESTAMP,
}


def _strip_optional(annotation: Any) -> tuple[Any, bool]:
    origin = get_origin(annotation)
    if origin not in (Union, types.UnionType):
        return annotation, False
    args = get_args(annotation)
    concrete = [arg for arg in args if arg is not type(None)]
    if len(concrete) != 1:
        raise ContractDefinitionError(
            f"union {annotation!r} is not supported - a column has exactly one type"
        )
    return concrete[0], len(concrete) < len(args)


def _literal_type(values: tuple[Any, ...]) -> LogicalType:
    kinds = {type(value) for value in values}
    if len(kinds) != 1:
        raise ContractDefinitionError(f"Literal{list(values)!r} mixes value types")
    return resolve(kinds.pop())[0]


def resolve(annotation: Any) -> tuple[LogicalType, bool]:
    """Return `(logical_type, nullable)` for a field annotation."""
    annotation, nullable = _strip_optional(annotation)
    origin = get_origin(annotation)

    if origin is Annotated:
        logical, inner_nullable = resolve(get_args(annotation)[0])
        return logical, nullable or inner_nullable
    if origin is Literal:
        return _literal_type(get_args(annotation)), nullable
    if origin in (list, tuple, set, frozenset):
        args = [arg for arg in get_args(annotation) if arg is not Ellipsis]
        if args == [str]:
            return LogicalType.STRING_LIST, nullable
        return LogicalType.JSON, nullable
    if origin is dict or annotation is dict:
        return LogicalType.JSON, nullable
    if isinstance(annotation, type) and issubclass(annotation, Enum):
        return _literal_type(tuple(member.value for member in annotation)), nullable
    if annotation in _SCALARS:
        return _SCALARS[annotation], nullable

    raise ContractDefinitionError(f"annotation {annotation!r} has no logical column type")
