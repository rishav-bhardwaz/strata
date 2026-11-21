"""The batch envelope - the unit that travels from a producer to the warehouse.

A batch is content-addressed: its id is derived from the contract, the
producer, its partition (for example run and unit ids), its position and the
hashes of its records. Sending the same batch twice therefore produces the
same id and the same landing object key, and the loader turns the second
copy into a no-op. That is what makes at-least-once delivery safe.
"""

from __future__ import annotations

import datetime as dt
import gzip
import hashlib
import json
from collections.abc import Mapping
from dataclasses import dataclass, field
from functools import cached_property
from typing import Any

from strata.contracts.registry import parse_qualified

ENVELOPE_FORMAT = "strata.batch/1"
LANDING_PREFIX = "landing"


@dataclass(frozen=True)
class Producer:
    name: str
    version: str


@dataclass(frozen=True)
class Batch:
    contract: str
    producer: Producer
    partition: Mapping[str, str]
    sequence: int
    records: tuple[dict[str, Any], ...]
    record_hashes: tuple[str, ...]
    produced_at: dt.datetime = field(default_factory=lambda: dt.datetime.now(dt.UTC))

    def __post_init__(self) -> None:
        if len(self.records) != len(self.record_hashes):
            raise ValueError("every record needs exactly one hash")
        if self.produced_at.tzinfo is None:
            raise ValueError("produced_at must be timezone-aware")

    @cached_property
    def batch_id(self) -> str:
        identity = "\n".join(
            [
                self.contract,
                f"{self.producer.name}/{self.producer.version}",
                json.dumps(dict(sorted(self.partition.items())), separators=(",", ":")),
                str(self.sequence),
                *self.record_hashes,
            ]
        )
        return hashlib.sha256(identity.encode()).hexdigest()[:40]

    @property
    def object_key(self) -> str:
        name, version = parse_qualified(self.contract)
        day = self.produced_at.astimezone(dt.UTC).strftime("%Y-%m-%d")
        return f"{LANDING_PREFIX}/{name}/v{version}/dt={day}/{self.batch_id}.json.gz"

    def encode(self) -> bytes:
        payload = {
            "format": ENVELOPE_FORMAT,
            "batch_id": self.batch_id,
            "contract": self.contract,
            "producer": {"name": self.producer.name, "version": self.producer.version},
            "partition": dict(self.partition),
            "sequence": self.sequence,
            "produced_at": self.produced_at.isoformat(),
            "record_count": len(self.records),
            "records": [
                {"hash": h, "data": r}
                for h, r in zip(self.record_hashes, self.records, strict=True)
            ],
        }
        raw = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode()
        return gzip.compress(raw, compresslevel=6, mtime=0)

    @classmethod
    def decode(cls, data: bytes) -> Batch:
        payload = json.loads(gzip.decompress(data))
        if payload.get("format") != ENVELOPE_FORMAT:
            raise ValueError(f"unsupported envelope format {payload.get('format')!r}")
        batch = cls(
            contract=payload["contract"],
            producer=Producer(**payload["producer"]),
            partition=payload["partition"],
            sequence=int(payload["sequence"]),
            records=tuple(item["data"] for item in payload["records"]),
            record_hashes=tuple(item["hash"] for item in payload["records"]),
            produced_at=dt.datetime.fromisoformat(payload["produced_at"]),
        )
        if batch.batch_id != payload["batch_id"]:
            raise ValueError(
                f"batch id mismatch: envelope says {payload['batch_id']}, content is {batch.batch_id}"
            )
        return batch
