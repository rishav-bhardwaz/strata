from strata.contracts import default_registry


def test_builtin_contracts_are_discovered_through_entry_points():
    registry = default_registry()
    assert {c.spec.qualified for c in registry} >= {
        "jobs.posting@v1",
        "jobs.sighting@v1",
        "ops.unit_outcome@v1",
    }
