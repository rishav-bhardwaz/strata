"""`strata` command line.

    strata contracts list | show NAME | ddl NAME --dialect duckdb | check | lock
    strata load       --warehouse URL --landing URI
    strata reconcile  --warehouse URL --landing URI
    strata index      --warehouse URL --landing URI [--contract NAME]
    strata sync       --warehouse URL --landing URI    (load + index + reconcile)

Warehouse and landing default to $STRATA_WAREHOUSE_URL and $STRATA_LANDING_URI.
"""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

import typer

from strata import __version__
from strata.contracts.compat import ContractSnapshot
from strata.contracts.lock import DEFAULT_LOCK_PATH, ContractLock
from strata.contracts.registry import default_registry
from strata.engine import connect
from strata.engine.dialect import DUCKDB, POSTGRES
from strata.errors import StrataError
from strata.loader import Loader
from strata.loader.evolve import physical_columns
from strata.ops.index import publish_key_index
from strata.ops.reconcile import reconcile
from strata.storage import open_storage

app = typer.Typer(
    no_args_is_help=True, add_completion=False, help="Contract-first warehouse toolkit."
)
contracts_app = typer.Typer(no_args_is_help=True, help="Inspect and lock data contracts.")
app.add_typer(contracts_app, name="contracts")

Warehouse = Annotated[
    str,
    typer.Option(
        "--warehouse",
        "-w",
        envvar="STRATA_WAREHOUSE_URL",
        help="duckdb:///path or postgresql://...",
    ),
]
Landing = Annotated[
    str,
    typer.Option(
        "--landing", "-l", envvar="STRATA_LANDING_URI", help="file:///path or s3://bucket/prefix"
    ),
]
LockPath = Annotated[Path, typer.Option("--lock", help="Path to contracts.lock.json")]


def _fail(message: str) -> None:
    typer.secho(message, fg=typer.colors.RED, err=True)
    raise typer.Exit(1)


@app.callback(invoke_without_command=True)
def main(version: Annotated[bool, typer.Option("--version", help="Show version.")] = False) -> None:
    if version:
        typer.echo(__version__)
        raise typer.Exit()


@contracts_app.command("list")
def contracts_list() -> None:
    """Every installed contract, by name and version."""
    for contract in default_registry():
        spec = contract.spec
        typer.echo(
            f"{spec.qualified:<24} key={','.join(spec.key):<18} owner={spec.owner:<8} {spec.description}"
        )


@contracts_app.command("show")
def contracts_show(name: str) -> None:
    """Columns of one contract (NAME or NAME@vN)."""
    contract = default_registry().resolve(name)
    snapshot = ContractSnapshot.of(contract)
    typer.echo(f"{snapshot.qualified}  key={snapshot.key}  event_time={snapshot.event_time}")
    for column in contract.columns():
        null = "null" if column.nullable else "required"
        role = " (key)" if column.name in snapshot.key else ""
        typer.echo(f"  {column.name:<24} {column.type.value:<12} {null:<9}{role}")


@contracts_app.command("ddl")
def contracts_ddl(
    name: str,
    dialect: Annotated[str, typer.Option(help="duckdb or postgres")] = "duckdb",
    schema: str = "raw",
) -> None:
    """The raw-table DDL a contract produces on an engine."""
    dialects = {"duckdb": DUCKDB, "postgres": POSTGRES}
    if dialect not in dialects:
        _fail(f"unknown dialect '{dialect}' (choose from {', '.join(dialects)})")
    contract = default_registry().resolve(name)
    typer.echo(
        dialects[dialect].create_table(schema, contract.spec.table, physical_columns(contract))
        + ";"
    )


@contracts_app.command("check")
def contracts_check(lock: LockPath = DEFAULT_LOCK_PATH) -> None:
    """Fail if an installed contract broke a locked (published) version."""
    status = ContractLock.read(lock).check(default_registry())
    for qualified in status.unlocked:
        typer.secho(
            f"unlocked   {qualified} (run `strata contracts lock` to publish)",
            fg=typer.colors.YELLOW,
        )
    for qualified in status.evolved:
        typer.secho(
            f"evolved    {qualified} (compatible growth, re-lock to record it)",
            fg=typer.colors.YELLOW,
        )
    if not status.ok:
        _fail("\n".join(str(v) for v in status.violations))
    typer.secho(
        f"ok - {len(default_registry())} contracts compatible with {lock}", fg=typer.colors.GREEN
    )


@contracts_app.command("lock")
def contracts_lock(lock: LockPath = DEFAULT_LOCK_PATH) -> None:
    """Record the installed contracts as published."""
    try:
        updated = ContractLock.read(lock).updated(default_registry())
    except ValueError as error:
        _fail(str(error))
    updated.write(lock)
    typer.echo(f"locked {len(updated.snapshots)} contracts -> {lock}")


@app.command()
def load(warehouse: Warehouse, landing: Landing, prefix: str = "landing/") -> None:
    """Load every new landing batch into raw, exactly once."""
    with connect(warehouse) as adapter:
        report = Loader(adapter).load_storage(open_storage(landing), prefix)
    for result in report.results:
        if result.detail:
            typer.secho(
                f"{result.status.value:<9} {result.object_uri}: {result.detail}",
                fg=typer.colors.YELLOW,
            )
    typer.echo(report.summary())


@app.command("reconcile")
def reconcile_cmd(warehouse: Warehouse, landing: Landing, prefix: str = "landing/") -> None:
    """Compare landing objects, receipts and raw rows. Non-zero exit on drift."""
    with connect(warehouse) as adapter:
        report = reconcile(adapter, open_storage(landing), prefix=prefix)
    for issue in report.issues:
        typer.echo(str(issue))
    typer.echo(f"{report.objects} objects, {report.receipts} receipts, {len(report.issues)} issues")
    if not report.ok:
        raise typer.Exit(1)


@app.command()
def index(
    warehouse: Warehouse,
    landing: Landing,
    contract: Annotated[
        list[str] | None, typer.Option(help="Contract name; repeatable. Default: all")
    ] = None,
) -> None:
    """Publish key indexes so producers can skip work they already did."""
    registry = default_registry()
    targets = [registry.resolve(name) for name in contract] if contract else list(registry)
    storage = open_storage(landing)
    with connect(warehouse) as adapter:
        for target in targets:
            published = publish_key_index(adapter, storage, target)
            typer.echo(f"{published.contract:<24} {published.keys:>8} keys -> {published.uri}")


@app.command()
def sync(warehouse: Warehouse, landing: Landing) -> None:
    """load, then index, then reconcile - the scheduled warehouse cycle."""
    load(warehouse, landing)
    index(warehouse, landing, None)
    reconcile_cmd(warehouse, landing)


def run() -> None:
    try:
        app()
    except StrataError as error:
        _fail(f"{type(error).__name__}: {error}")


if __name__ == "__main__":
    run()
