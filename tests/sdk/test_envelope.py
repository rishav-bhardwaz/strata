import datetime as dt
import gzip
import json

import pytest

from strata.sdk.envelope import Batch, Producer

T = dt.datetime(2026, 11, 20, 18, 30, tzinfo=dt.UTC)


def batch(**overrides):
    base = {
        "contract": "jobs.posting@v1",
        "producer": Producer("trawl", "0.1.0"),
        "partition": {"run_id": "r1", "unit_id": "u1"},
        "sequence": 0,
        "records": ({"a": 1}, {"a": 2}),
        "record_hashes": ("h1", "h2"),
        "produced_at": T,
    }
    return Batch(**{**base, **overrides})


def test_id_is_deterministic_and_ignores_produced_at():
    assert batch().batch_id == batch(produced_at=T + dt.timedelta(days=1)).batch_id


@pytest.mark.parametrize(
    "overrides",
    [
        {"sequence": 1},
        {"partition": {"run_id": "r2", "unit_id": "u1"}},
        {"record_hashes": ("h1", "h3")},
        {"producer": Producer("trawl", "0.2.0")},
    ],
)
def test_id_changes_with_identity(overrides):
    assert batch().batch_id != batch(**overrides).batch_id


def test_partition_order_does_not_matter():
    assert (
        batch(partition={"unit_id": "u1", "run_id": "r1"}).batch_id == batch().batch_id
    )


def test_round_trip():
    original = batch()
    decoded = Batch.decode(original.encode())
    assert decoded == original
    assert decoded.batch_id == original.batch_id


def test_encoding_is_byte_stable():
    assert batch().encode() == batch().encode()


def test_tampered_envelope_is_rejected():
    payload = json.loads(gzip.decompress(batch().encode()))
    payload["records"][0]["hash"] = "evil"
    with pytest.raises(ValueError, match="batch id mismatch"):
        Batch.decode(gzip.compress(json.dumps(payload).encode()))


def test_object_key_layout():
    key = batch().object_key
    assert key.startswith("landing/jobs.posting/v1/dt=2026-11-20/")
    assert key.endswith(".json.gz")


def test_naive_timestamp_is_rejected():
    with pytest.raises(ValueError, match="timezone"):
        batch(produced_at=dt.datetime(2026, 1, 1))
