"""Validate rows against a contract, chunk them, and hand batches to a sink.

Invalid rows are rejected individually and reported, never raised: one bad
listing must not cost the other 49. Chunking is bounded by both record count
and serialised size, because the expensive failure mode is a batch that is
too big for whatever is downstream.
"""

from __future__ import annotations

import json
from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass, field
from typing import Any

from pydantic import ValidationError

from strata.contracts.base import Contract
from strata.sdk.envelope import Batch, Producer
from strata.sdk.sinks import Sink

DEFAULT_MAX_RECORDS = 500
DEFAULT_MAX_BYTES = 2_000_000
MAX_REPORTED_REJECTIONS = 20


@dataclass(frozen=True)
class Rejection:
    index: int
    errors: tuple[str, ...]


@dataclass
class PublishReport:
    contract: str
    accepted: int = 0
    rejected: int = 0
    batches: list[str] = field(default_factory=list)
    raw_bytes: int = 0
    rejections: list[Rejection] = field(default_factory=list)

    def merge(self, other: PublishReport) -> PublishReport:
        self.accepted += other.accepted
        self.rejected += other.rejected
        self.batches.extend(other.batches)
        self.raw_bytes += other.raw_bytes
        room = MAX_REPORTED_REJECTIONS - len(self.rejections)
        self.rejections.extend(other.rejections[: max(room, 0)])
        return self


def _errors(error: ValidationError) -> tuple[str, ...]:
    return tuple(
        f"{'.'.join(str(p) for p in issue['loc']) or '<root>'}: {issue['msg']}"
        for issue in error.errors()
    )


class Publisher:
    def __init__(
        self,
        sink: Sink,
        producer: Producer,
        *,
        max_records: int = DEFAULT_MAX_RECORDS,
        max_bytes: int = DEFAULT_MAX_BYTES,
    ) -> None:
        if max_records < 1 or max_bytes < 1:
            raise ValueError("batch limits must be positive")
        self.sink = sink
        self.producer = producer
        self.max_records = max_records
        self.max_bytes = max_bytes

    def publish(
        self,
        contract: type[Contract],
        rows: Iterable[Contract | Mapping[str, Any]],
        *,
        partition: Mapping[str, str],
    ) -> PublishReport:
        report = PublishReport(contract=contract.spec.qualified)
        valid: list[tuple[dict[str, Any], int]] = []

        for index, row in enumerate(rows):
            try:
                model = row if isinstance(row, contract) else contract.model_validate(row)
            except ValidationError as error:
                report.rejected += 1
                if len(report.rejections) < MAX_REPORTED_REJECTIONS:
                    report.rejections.append(Rejection(index, _errors(error)))
                continue
            record = model.to_record()
            size = len(json.dumps(record, ensure_ascii=False, separators=(",", ":")).encode())
            valid.append((record, size))

        for sequence, chunk in enumerate(self._chunks(valid)):
            batch = Batch(
                contract=contract.spec.qualified,
                producer=self.producer,
                partition=dict(partition),
                sequence=sequence,
                records=tuple(record for record, _ in chunk),
                record_hashes=tuple(contract.record_hash(record) for record, _ in chunk),
            )
            report.batches.append(self.sink.write(batch))
            report.accepted += len(chunk)
            report.raw_bytes += sum(size for _, size in chunk)

        return report

    def _chunks(
        self, rows: list[tuple[dict[str, Any], int]]
    ) -> Iterator[list[tuple[dict[str, Any], int]]]:
        chunk: list[tuple[dict[str, Any], int]] = []
        chunk_bytes = 0
        for row in rows:
            full = len(chunk) >= self.max_records or chunk_bytes + row[1] > self.max_bytes
            if chunk and full:
                yield chunk
                chunk, chunk_bytes = [], 0
            chunk.append(row)
            chunk_bytes += row[1]
        if chunk:
            yield chunk
