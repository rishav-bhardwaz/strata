# Same loop as strata's own demo, for a domain strata has never heard of.
WAREHOUSE ?= duckdb:///$(CURDIR)/food.duckdb
LANDING   ?= file://$(CURDIR)/.landing

.PHONY: demo contracts clean

demo: clean
	uv run python -m food_delivery.simulate --landing .landing
	uv run strata sync -w $(WAREHOUSE) -l $(LANDING)
	uv run python -m food_delivery.report $(WAREHOUSE)

contracts:
	uv run strata contracts list

clean:
	rm -rf .landing food.duckdb food.duckdb.wal
