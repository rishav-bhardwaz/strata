import pytest

from strata.contracts.base import Contract, ContractSpec
from strata.errors import SchemaEvolutionError
from strata.loader.evolve import apply_plan, plan_table


class V1(Contract):
    spec = ContractSpec(name="test.evo", version=1, key=("id",))
    id: str


class V1Grown(Contract):
    spec = ContractSpec(name="test.evo", version=1, key=("id",))
    id: str
    note: str | None = None


class V1Required(Contract):
    spec = ContractSpec(name="test.evo", version=1, key=("id",))
    id: str
    must: int


class V1Retyped(Contract):
    spec = ContractSpec(name="test.evo", version=1, key=("id",))
    id: int


def test_creates_then_noop(warehouse):
    plan = plan_table(warehouse, "raw", V1)
    assert plan.create
    apply_plan(warehouse, plan)
    assert plan_table(warehouse, "raw", V1).noop
    assert "_batch_id" in warehouse.existing_columns("raw", "test__evo_v1")


def test_adds_nullable_columns(warehouse):
    apply_plan(warehouse, plan_table(warehouse, "raw", V1))
    plan = plan_table(warehouse, "raw", V1Grown)
    assert [c.name for c in plan.add] == ["note"]
    apply_plan(warehouse, plan)
    assert "note" in warehouse.existing_columns("raw", "test__evo_v1")


@pytest.mark.parametrize(
    ("contract", "message"), [(V1Required, "required"), (V1Retyped, "but the contract says")]
)
def test_refuses_unsafe_evolution(warehouse, contract, message):
    apply_plan(warehouse, plan_table(warehouse, "raw", V1))
    with pytest.raises(SchemaEvolutionError, match=message):
        plan_table(warehouse, "raw", contract)
