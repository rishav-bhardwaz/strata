"""Where a publisher sends finished batches.

`LandingSink` is the production path: batches become immutable objects in the
landing zone and the warehouse loads them on its own schedule. The producer
never holds a database connection. `CallbackSink` hands batches straight to a
loader for local development; `MemorySink` collects them for tests.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any, Protocol, runtime_checkable

from strata.sdk.envelope import Batch
from strata.storage.base import Storage


@runtime_checkable
class Sink(Protocol):
    def write(self, batch: Batch) -> str:
        """Persist the batch and return where it went."""


class LandingSink:
    def __init__(self, storage: Storage) -> None:
        self.storage = storage

    def write(self, batch: Batch) -> str:
        return self.storage.put(batch.object_key, batch.encode())


class CallbackSink:
    def __init__(self, callback: Callable[[Batch], Any], label: str = "callback") -> None:
        self._callback = callback
        self._label = label

    def write(self, batch: Batch) -> str:
        self._callback(batch)
        return f"{self._label}:{batch.batch_id}"


class MemorySink:
    def __init__(self) -> None:
        self.batches: list[Batch] = []

    def write(self, batch: Batch) -> str:
        self.batches.append(batch)
        return f"memory:{batch.batch_id}"

    def records(self, contract: str | None = None) -> list[dict[str, Any]]:
        return [
            record
            for batch in self.batches
            if contract is None or batch.contract == contract
            for record in batch.records
        ]
