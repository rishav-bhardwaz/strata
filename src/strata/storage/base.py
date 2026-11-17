"""Object storage abstraction for the landing zone and published indexes.

Keys are always forward-slash relative paths. Implementations must make `put`
atomic (a reader never sees half an object) and `list` deterministic (sorted).
"""

from __future__ import annotations

import re
from abc import ABC, abstractmethod
from collections.abc import Iterator
from urllib.parse import ParseResult

from strata.errors import StorageError

_SAFE_KEY = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._=@/-]*$")


def validate_key(key: str) -> str:
    parts = key.split("/")
    if not _SAFE_KEY.match(key) or any(part in ("", ".", "..") for part in parts):
        raise StorageError(f"invalid storage key {key!r}")
    return key


class Storage(ABC):
    scheme: str

    @classmethod
    @abstractmethod
    def from_uri(cls, uri: ParseResult) -> Storage: ...

    @property
    @abstractmethod
    def uri(self) -> str: ...

    @abstractmethod
    def put(self, key: str, data: bytes) -> str:
        """Store `data` under `key` atomically; return the object's full URI."""

    @abstractmethod
    def get(self, key: str) -> bytes: ...

    @abstractmethod
    def exists(self, key: str) -> bool: ...

    @abstractmethod
    def list(self, prefix: str = "") -> Iterator[str]:
        """Keys under `prefix`, sorted."""

    def object_uri(self, key: str) -> str:
        return f"{self.uri.rstrip('/')}/{validate_key(key)}"
