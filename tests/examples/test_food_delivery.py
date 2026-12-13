"""The food-delivery example must keep working: it is the proof strata is not a jobs tool."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[2] / "examples" / "food_delivery" / "src"))

from food_delivery.contracts import CONTRACTS
from food_delivery.report import QUERIES
from food_delivery.simulate import simulate

from strata.contracts import ContractRegistry
from strata.engine import connect
from strata.loader import Loader
from strata.ops.reconcile import reconcile
from strata.storage.local import LocalStorage

pytest.importorskip("duckdb")


@pytest.fixture
def registry() -> ContractRegistry:
    registry = ContractRegistry()
    for contract in CONTRACTS:
        registry.register(contract)
    return registry


def test_a_non_jobs_domain_loads_end_to_end(tmp_path, registry):
    landing = LocalStorage(tmp_path)
    summary = simulate(landing, orders=60)
    assert summary.rejected == 1  # the negative amount never reaches the landing zone

    with connect("duckdb:///:memory:") as warehouse:
        report = Loader(warehouse, registry).load_storage(landing)
        assert not [r for r in report.results if r.detail]
        assert warehouse.scalar("SELECT count(*) FROM raw.food__restaurant_v1") == 12
        events = warehouse.scalar("SELECT count(*) FROM raw.food__order_event_v1")
        assert events == summary.order_events  # the retried batch counted once
        assert warehouse.scalar("SELECT count(*) FROM raw.food__rider_ping_v1") == summary.pings
        assert (
            warehouse.scalar("SELECT count(*) FROM raw.food__order_event_v1 WHERE amount_inr < 0")
            == 0
        )
        assert reconcile(warehouse, landing, registry=registry).ok

        again = Loader(warehouse, registry).load_storage(landing)
        assert all(r.status.value != "loaded" for r in again.results)

        for title, (header, sql) in QUERIES.items():
            rows = warehouse.query(sql)
            assert rows, title
            assert all(len(row) == len(header.split()) for row in rows), title
