"""A compact, exact set of business keys a contract already holds.

The warehouse publishes one per contract (see `strata.ops.index`); producers
download it once per process and ask "have you seen this key?" before doing
expensive work - fetching a job description, say. It is exact rather than a
Bloom filter on purpose: a false positive would silently skip a new record.

Each key is stored as a 12-byte BLAKE2b digest (collision odds are negligible
below billions of keys), so 100k keys cost about 1.2 MB before gzip.
"""

from __future__ import annotations

import gzip
import hashlib
import struct
from collections.abc import Iterable

from strata.contracts.base import Contract
from strata.errors import StorageError
from strata.storage.base import Storage

DIGEST_BYTES = 12
_MAGIC = b"STKI\x01"
INDEX_PREFIX = "indexes"


def digest(key: str) -> bytes:
    return hashlib.blake2b(key.encode(), digest_size=DIGEST_BYTES).digest()


class KeyIndex:
    __slots__ = ("_digests",)

    def __init__(self, digests: Iterable[bytes] = ()) -> None:
        self._digests = frozenset(digests)

    @classmethod
    def from_keys(cls, keys: Iterable[str]) -> KeyIndex:
        return cls(digest(key) for key in keys)

    def __contains__(self, key: object) -> bool:
        return isinstance(key, str) and digest(key) in self._digests

    def __len__(self) -> int:
        return len(self._digests)

    def dumps(self) -> bytes:
        body = b"".join(sorted(self._digests))
        return gzip.compress(_MAGIC + struct.pack(">I", len(self._digests)) + body, mtime=0)

    @classmethod
    def loads(cls, data: bytes) -> KeyIndex:
        raw = gzip.decompress(data)
        if not raw.startswith(_MAGIC):
            raise ValueError("not a strata key index")
        (count,) = struct.unpack(">I", raw[len(_MAGIC) : len(_MAGIC) + 4])
        body = raw[len(_MAGIC) + 4 :]
        if len(body) != count * DIGEST_BYTES:
            raise ValueError("truncated key index")
        return cls(body[i : i + DIGEST_BYTES] for i in range(0, len(body), DIGEST_BYTES))

    @staticmethod
    def object_key(contract: type[Contract]) -> str:
        return f"{INDEX_PREFIX}/{contract.spec.name}/v{contract.spec.version}/keys.bin.gz"


class KeyIndexReader:
    """Loads published indexes; a missing index reads as empty (cold start)."""

    def __init__(self, storage: Storage) -> None:
        self.storage = storage

    def load(self, contract: type[Contract]) -> KeyIndex:
        try:
            return KeyIndex.loads(self.storage.get(KeyIndex.object_key(contract)))
        except StorageError:
            return KeyIndex()
