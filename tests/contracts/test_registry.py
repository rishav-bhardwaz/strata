import pytest

from strata.contracts.base import Contract, ContractSpec
from strata.contracts.registry import ContractRegistry, parse_qualified
from strata.errors import ContractDefinitionError, UnknownContractError


class ThingV1(Contract):
    spec = ContractSpec(name="test.thing", version=1, key=("id",))
    id: str


class ThingV2(Contract):
    spec = ContractSpec(name="test.thing", version=2, key=("id",))
    id: str
    size: int | None = None


def test_latest_version_wins_when_unspecified():
    registry = ContractRegistry([ThingV1, ThingV2])
    assert registry.get("test.thing") is ThingV2
    assert registry.get("test.thing", 1) is ThingV1
    assert registry.resolve("test.thing@v1") is ThingV1
    assert registry.versions("test.thing") == [1, 2]
    assert len(registry) == 2
    assert "test.thing@v2" in registry
    assert "test.thing@v9" not in registry


def test_unknown_lookups_raise():
    registry = ContractRegistry([ThingV1])
    with pytest.raises(UnknownContractError):
        registry.get("nope")
    with pytest.raises(UnknownContractError):
        registry.get("test.thing", 7)


def test_duplicate_qualified_name_is_rejected():
    class Impostor(Contract):
        spec = ContractSpec(name="test.thing", version=1, key=("id",))
        id: str

    registry = ContractRegistry([ThingV1])
    with pytest.raises(ContractDefinitionError, match="registered twice"):
        registry.register(Impostor)


def test_registering_the_same_class_twice_is_harmless():
    registry = ContractRegistry([ThingV1, ThingV1])
    assert len(registry) == 1


@pytest.mark.parametrize(
    ("qualified", "expected"),
    [("jobs.posting@v3", ("jobs.posting", 3)), ("jobs.posting", ("jobs.posting", None))],
)
def test_parse_qualified(qualified, expected):
    assert parse_qualified(qualified) == expected
