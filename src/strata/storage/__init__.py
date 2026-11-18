"""Storage backends, resolved from a URI.

    file:///abs/path  or  /abs/path   -> LocalStorage
    s3://bucket/prefix                -> S3Storage
    <scheme>://...                    -> any `strata.storage` plugin named <scheme>
"""

from __future__ import annotations

from urllib.parse import urlparse

from strata._plugins import STORAGE_GROUP, load_named
from strata.errors import PluginLoadError, StorageError
from strata.storage.base import Storage, validate_key

__all__ = ["Storage", "open_storage", "validate_key"]


def open_storage(uri: str) -> Storage:
    if "://" not in uri:
        uri = f"file://{uri}" if uri.startswith("/") else uri
    parsed = urlparse(uri)
    if not parsed.scheme:
        raise StorageError(f"storage URI {uri!r} must be absolute (file:///..., s3://...)")
    try:
        backend = load_named(STORAGE_GROUP, parsed.scheme).obj
    except PluginLoadError as error:
        raise StorageError(str(error)) from error
    if not (isinstance(backend, type) and issubclass(backend, Storage)):
        raise StorageError(f"storage plugin '{parsed.scheme}' is not a Storage subclass")
    return backend.from_uri(parsed)
