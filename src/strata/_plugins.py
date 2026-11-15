"""One discovery path for every extension point.

Contracts, engines and storage backends are all found through Python entry
points. strata's own built-ins are declared in `pyproject.toml` exactly like a
third-party plugin would be, so there is no "special" built-in code path that
plugins cannot reach.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import cache
from importlib.metadata import EntryPoint, entry_points
from typing import Any

from strata.errors import PluginLoadError

CONTRACTS_GROUP = "strata.contracts"
ENGINES_GROUP = "strata.engines"
STORAGE_GROUP = "strata.storage"


@dataclass(frozen=True)
class LoadedPlugin:
    group: str
    name: str
    value: str
    obj: Any


def _load(entry_point: EntryPoint, group: str) -> LoadedPlugin:
    try:
        obj = entry_point.load()
    except Exception as error:  # an import error inside a plugin is the plugin's bug
        raise PluginLoadError(
            f"plugin '{entry_point.name}' in group '{group}' ({entry_point.value}) "
            f"failed to load: {type(error).__name__}: {error}"
        ) from error
    return LoadedPlugin(group=group, name=entry_point.name, value=entry_point.value, obj=obj)


@cache
def load_group(group: str) -> tuple[LoadedPlugin, ...]:
    """Load every plugin of a group, sorted by name for deterministic order."""
    found = sorted(entry_points(group=group), key=lambda ep: ep.name)
    return tuple(_load(ep, group) for ep in found)


def load_named(group: str, name: str) -> LoadedPlugin:
    for plugin in load_group(group):
        if plugin.name == name:
            return plugin
    available = ", ".join(p.name for p in load_group(group)) or "none"
    raise PluginLoadError(f"no plugin named '{name}' in group '{group}' (available: {available})")
