"""Warehouse engines, resolved from a URL scheme through the plugin registry.

    connect("duckdb:///path/warehouse.duckdb")
    connect("postgresql://user:pass@host/db")
"""

from __future__ import annotations

from urllib.parse import urlparse

from strata._plugins import ENGINES_GROUP, load_named
from strata.engine.base import WarehouseAdapter
from strata.errors import EngineError, PluginLoadError

__all__ = ["WarehouseAdapter", "connect"]

_ALIASES = {"postgres": "postgresql"}


def connect(url: str) -> WarehouseAdapter:
    scheme = urlparse(url).scheme
    if not scheme:
        raise EngineError(f"warehouse URL {url!r} has no scheme")
    try:
        adapter = load_named(ENGINES_GROUP, _ALIASES.get(scheme, scheme)).obj
    except PluginLoadError as error:
        raise EngineError(str(error)) from error
    if not (isinstance(adapter, type) and issubclass(adapter, WarehouseAdapter)):
        raise EngineError(f"engine plugin '{scheme}' is not a WarehouseAdapter")
    return adapter.from_url(url)
