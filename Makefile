# Common workflows. Everything runs through uv; nothing needs a global install.
WAREHOUSE ?= duckdb:///$(CURDIR)/warehouse.duckdb
LANDING   ?= file://$(CURDIR)/.landing
DBT       := cd transform && STRATA_DUCKDB_PATH=$(CURDIR)/warehouse.duckdb uv run dbt

.PHONY: install lint test check demo sync dbt docs clean

install:
	uv sync --all-extras

lint:
	uv run ruff check .
	uv run ruff format --check .
	uv run mypy src

test:
	uv run pytest

check: lint test
	uv run strata contracts check

demo: clean
	uv run python scripts/demo.py --landing .landing
	$(MAKE) sync dbt

sync:
	uv run strata sync -w $(WAREHOUSE) -l $(LANDING)

dbt:
	$(DBT) build --profiles-dir .

docs:
	$(DBT) docs generate --profiles-dir .

clean:
	rm -rf .landing warehouse.duckdb warehouse.duckdb.wal transform/target transform/logs
