import datetime as dt

import pytest
from pydantic import ValidationError

from strata.contracts.ops import UnitOutcomeV1

T0 = dt.datetime(2026, 12, 1, tzinfo=dt.UTC)


def outcome(**overrides):
    base = {
        "run_id": "r",
        "unit_id": "u",
        "producer": "trawl",
        "producer_version": "0.1.0",
        "source": "linkedin",
        "kind": "search",
        "label": "linkedin: site engineer @ Pune",
        "status": "SUCCESS",
        "listings_found": 10,
        "listings_new": 4,
        "listings_known": 6,
        "started_at": T0,
        "finished_at": T0 + dt.timedelta(seconds=3),
        "duration_ms": 3000,
    }
    return UnitOutcomeV1(**{**base, **overrides})


def test_valid_outcome():
    assert outcome().status == "SUCCESS"


@pytest.mark.parametrize(
    "overrides",
    [
        {"finished_at": T0 - dt.timedelta(seconds=1)},
        {"listings_new": 9},
        {"status": "BLOCKED"},
        {"status": "MAYBE"},
    ],
)
def test_inconsistent_outcomes_are_rejected(overrides):
    with pytest.raises(ValidationError):
        outcome(**overrides)


def test_blocked_with_reason_is_fine():
    assert (
        outcome(
            status="BLOCKED",
            blocked_reason="HTTP 403",
            listings_found=0,
            listings_new=0,
            listings_known=0,
        ).status
        == "BLOCKED"
    )
