import pytest

from strata.contracts.base import Contract, ContractSpec
from strata.contracts.lock import ContractLock
from strata.contracts.registry import ContractRegistry


def make(*fields_):
    namespace = {"__annotations__": {}, "spec": ContractSpec(name="test.l", version=1, key=("id",))}
    namespace["__annotations__"]["id"] = str
    for name, annotation, default in fields_:
        namespace["__annotations__"][name] = annotation
        namespace[name] = default
    return type("L", (Contract,), namespace)


def test_round_trip(tmp_path):
    lock = ContractLock().updated(ContractRegistry([make()]))
    path = tmp_path / "contracts.lock.json"
    lock.write(path)
    assert ContractLock.read(path).snapshots == lock.snapshots


def test_new_contracts_are_reported_as_unlocked():
    status = ContractLock().check(ContractRegistry([make()]))
    assert status.ok
    assert status.unlocked == ("test.l@v1",)


def test_compatible_growth_is_evolved_not_violated():
    lock = ContractLock().updated(ContractRegistry([make()]))
    status = lock.check(ContractRegistry([make(("note", str | None, None))]))
    assert status.ok
    assert status.evolved == ("test.l@v1",)


def test_breaking_change_is_a_violation():
    lock = ContractLock().updated(ContractRegistry([make(("note", str | None, None))]))
    status = lock.check(ContractRegistry([make()]))
    assert not status.ok
    assert "field_removed" in str(status.violations[0])
    with pytest.raises(ValueError, match="refusing to lock"):
        lock.updated(ContractRegistry([make()]))


def test_removed_contract_is_a_violation():
    lock = ContractLock().updated(ContractRegistry([make()]))
    status = lock.check(ContractRegistry())
    assert "no longer installed" in str(status.violations[0])


def test_missing_lock_file_reads_as_empty(tmp_path):
    assert ContractLock.read(tmp_path / "absent.json").snapshots == {}
