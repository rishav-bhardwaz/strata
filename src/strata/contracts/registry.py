"""Contract registry.

Contracts are discovered from the `strata.contracts` entry-point group. Each
entry point resolves to either a contract class or an iterable of them.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from functools import cache

from strata._plugins import CONTRACTS_GROUP, load_group
from strata.contracts.base import Contract
from strata.errors import ContractDefinitionError, PluginLoadError, UnknownContractError

type ContractType = type[Contract]


def parse_qualified(qualified: str) -> tuple[str, int | None]:
    """`jobs.posting@v1` -> ("jobs.posting", 1); `jobs.posting` -> ("jobs.posting", None)."""
    name, sep, version = qualified.partition("@v")
    if not sep:
        return name, None
    if not version.isdigit():
        raise UnknownContractError(f"'{qualified}' is not '<name>@v<version>'")
    return name, int(version)


class ContractRegistry:
    def __init__(self, contracts: Iterable[ContractType] = ()) -> None:
        self._by_name: dict[str, dict[int, ContractType]] = {}
        for contract in contracts:
            self.register(contract)

    def register(self, contract: ContractType) -> ContractType:
        if not (isinstance(contract, type) and issubclass(contract, Contract)):
            raise ContractDefinitionError(f"{contract!r} is not a Contract subclass")
        if "spec" not in contract.__dict__:
            raise ContractDefinitionError(f"{contract.__name__} has no spec")
        spec = contract.spec
        versions = self._by_name.setdefault(spec.name, {})
        existing = versions.get(spec.version)
        if existing is not None and existing is not contract:
            raise ContractDefinitionError(
                f"{spec.qualified} is registered twice ({existing.__module__} and "
                f"{contract.__module__})"
            )
        versions[spec.version] = contract
        return contract

    def get(self, name: str, version: int | None = None) -> ContractType:
        versions = self._by_name.get(name)
        if not versions:
            raise UnknownContractError(f"no contract named '{name}'")
        if version is None:
            return versions[max(versions)]
        if version not in versions:
            raise UnknownContractError(
                f"'{name}' has no v{version} (known: {sorted(versions)})"
            )
        return versions[version]

    def resolve(self, qualified: str) -> ContractType:
        return self.get(*parse_qualified(qualified))

    def versions(self, name: str) -> list[int]:
        return sorted(self._by_name.get(name, {}))

    def __iter__(self) -> Iterator[ContractType]:
        for name in sorted(self._by_name):
            for version in sorted(self._by_name[name]):
                yield self._by_name[name][version]

    def __len__(self) -> int:
        return sum(len(versions) for versions in self._by_name.values())

    def __contains__(self, qualified: object) -> bool:
        if not isinstance(qualified, str):
            return False
        try:
            self.resolve(qualified)
        except UnknownContractError:
            return False
        return True

    @classmethod
    def discover(cls) -> ContractRegistry:
        registry = cls()
        for plugin in load_group(CONTRACTS_GROUP):
            exported = plugin.obj
            candidates = [exported] if isinstance(exported, type) else exported
            try:
                for contract in candidates:
                    registry.register(contract)
            except TypeError as error:
                raise PluginLoadError(
                    f"contract plugin '{plugin.name}' must export a Contract or an iterable "
                    f"of them, got {type(exported).__name__}"
                ) from error
        return registry


@cache
def default_registry() -> ContractRegistry:
    """The process-wide registry of every installed contract."""
    return ContractRegistry.discover()
