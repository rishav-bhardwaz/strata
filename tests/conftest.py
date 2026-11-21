import os

import pytest

from strata.engine import connect

POSTGRES_URL = os.environ.get("STRATA_TEST_POSTGRES_URL")
ENGINE_URLS = ["duckdb:///:memory:"] + ([POSTGRES_URL] if POSTGRES_URL else [])


@pytest.fixture(params=ENGINE_URLS, ids=lambda url: url.split(":", 1)[0])
def warehouse(request):
    """Every engine test runs on DuckDB, and on Postgres when one is configured."""
    adapter = connect(request.param)
    if adapter.name == "postgresql":
        for schema in ("raw", "meta", "scratch"):
            adapter.execute(f"DROP SCHEMA IF EXISTS {schema} CASCADE")
    yield adapter
    adapter.close()
