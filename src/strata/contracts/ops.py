"""The `ops` domain: facts about producers themselves.

`ops.unit_outcome` is one row per unit of work a producer ran. It exists so
that the warehouse - not the producer - can judge health over time. A single
run cannot tell "no jobs today" from "the site served us an empty page"; a
history of runs can (see the `mart_ops__source_health` dbt model).
"""

from __future__ import annotations

import datetime as dt
from typing import Literal, Self

from pydantic import Field, model_validator

from strata.contracts.base import Contract, ContractSpec

UnitStatus = Literal["SUCCESS", "EMPTY", "PARTIAL", "BLOCKED", "FAILED"]


class UnitOutcomeV1(Contract):
    spec = ContractSpec(
        name="ops.unit_outcome",
        version=1,
        key=("run_id", "unit_id"),
        event_time="finished_at",
        owner="trawl",
        description="How one unit of producer work went.",
    )

    run_id: str = Field(min_length=1)
    unit_id: str = Field(min_length=1)
    producer: str = Field(min_length=1)
    producer_version: str = Field(min_length=1)
    source: str = Field(min_length=1)
    kind: str = Field(min_length=1)
    label: str
    status: UnitStatus
    stop_reason: str | None = None
    pages_fetched: int = Field(default=0, ge=0)
    requests_made: int = Field(default=0, ge=0)
    listings_found: int = Field(default=0, ge=0)
    listings_new: int = Field(default=0, ge=0)
    listings_known: int = Field(default=0, ge=0)
    details_fetched: int = Field(default=0, ge=0)
    http_429_count: int = Field(default=0, ge=0)
    blocked_reason: str | None = None
    error: str | None = Field(default=None, max_length=4000)
    started_at: dt.datetime
    finished_at: dt.datetime
    duration_ms: int = Field(ge=0)

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        if self.finished_at < self.started_at:
            raise ValueError("finished_at is before started_at")
        if self.listings_new + self.listings_known > self.listings_found:
            raise ValueError("new + known listings exceed listings found")
        if self.status == "BLOCKED" and not self.blocked_reason:
            raise ValueError("a BLOCKED unit must say why")
        return self


CONTRACTS = (UnitOutcomeV1,)
