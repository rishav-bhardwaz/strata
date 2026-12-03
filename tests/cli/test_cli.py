import pytest
from typer.testing import CliRunner

import strata
from strata.cli import app
from strata.contracts.jobs import JobPostingV1
from strata.sdk import LandingSink, Producer, Publisher
from strata.storage.local import LocalStorage
from tests.factories import posting

runner = CliRunner()


def invoke(*args, **env):
    return runner.invoke(app, list(args), env=env or None)


def test_version():
    assert invoke("--version").stdout.strip() == strata.__version__


def test_contracts_list_and_show():
    listed = invoke("contracts", "list")
    assert "jobs.posting@v1" in listed.stdout
    shown = invoke("contracts", "show", "jobs.posting")
    assert "job_key" in shown.stdout
    assert "(key)" in shown.stdout


@pytest.mark.parametrize(("dialect", "needle"), [("duckdb", "JSON"), ("postgres", "JSONB")])
def test_ddl(dialect, needle):
    result = invoke("contracts", "ddl", "jobs.posting", "--dialect", dialect)
    assert result.exit_code == 0
    assert needle in result.stdout


def test_lock_then_check(tmp_path):
    lock = tmp_path / "contracts.lock.json"
    assert "unlocked" in invoke("contracts", "check", "--lock", str(lock)).stdout
    assert invoke("contracts", "lock", "--lock", str(lock)).exit_code == 0
    checked = invoke("contracts", "check", "--lock", str(lock))
    assert checked.exit_code == 0
    assert "ok -" in checked.stdout


def test_sync_end_to_end(tmp_path):
    landing = tmp_path / "landing"
    Publisher(LandingSink(LocalStorage(landing)), Producer("trawl", "0.1.0")).publish(
        JobPostingV1, [posting(1), posting(2)], partition={"run_id": "r"}
    )
    env = {
        "STRATA_WAREHOUSE_URL": f"duckdb://{tmp_path / 'w.duckdb'}",
        "STRATA_LANDING_URI": landing.as_uri(),
    }
    result = invoke("sync", **env)
    assert result.exit_code == 0, result.stdout
    assert "1 loaded (2 rows)" in result.stdout
    assert "0 issues" in result.stdout
    assert "jobs.posting@v1" in result.stdout
    assert "2 keys" in result.stdout

    again = invoke("load", **env)
    assert "0 loaded" in again.stdout
