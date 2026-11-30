import datetime as dt

import pytest

from strata.contracts.jobs import JobSightingV1
from strata.sdk.envelope import Producer
from strata.sdk.publisher import Publisher
from strata.sdk.sinks import CallbackSink, LandingSink, MemorySink
from strata.storage.local import LocalStorage

NOW = dt.datetime(2026, 11, 21, tzinfo=dt.UTC)
PRODUCER = Producer("trawl", "0.1.0")
PARTITION = {"run_id": "r", "unit_id": "u"}


def sighting(i):
    return {
        "job_key": f"{i:064x}",
        "source": "linkedin",
        "run_id": "r",
        "unit_id": "u",
        "seen_at": NOW,
    }


def test_rejects_bad_rows_individually():
    sink = MemorySink()
    rows = [sighting(1), {"job_key": "bad"}, sighting(2)]
    report = Publisher(sink, PRODUCER).publish(JobSightingV1, rows, partition=PARTITION)

    assert (report.accepted, report.rejected) == (2, 1)
    assert report.rejections[0].index == 1
    assert any(e.startswith("job_key") for e in report.rejections[0].errors)
    assert len(sink.records("jobs.sighting@v1")) == 2


def test_chunks_by_count():
    sink = MemorySink()
    rows = [sighting(i) for i in range(7)]
    report = Publisher(sink, PRODUCER, max_records=3).publish(
        JobSightingV1, rows, partition=PARTITION
    )
    assert [len(b.records) for b in sink.batches] == [3, 3, 1]
    assert [b.sequence for b in sink.batches] == [0, 1, 2]
    assert len(report.batches) == 3


def test_chunks_by_bytes():
    sink = MemorySink()
    rows = [sighting(i) for i in range(4)]
    Publisher(sink, PRODUCER, max_bytes=300).publish(JobSightingV1, rows, partition=PARTITION)
    assert all(len(b.records) <= 2 for b in sink.batches)
    assert sum(len(b.records) for b in sink.batches) == 4


def test_republishing_is_idempotent_at_the_object_level(tmp_path):
    storage = LocalStorage(tmp_path)
    publisher = Publisher(LandingSink(storage), PRODUCER)
    rows = [sighting(i) for i in range(3)]
    first = publisher.publish(JobSightingV1, rows, partition=PARTITION)
    second = publisher.publish(JobSightingV1, rows, partition=PARTITION)
    assert len(list(storage.list("landing/"))) == 1
    assert first.batches == second.batches


def test_callback_sink_receives_batches():
    seen = []
    Publisher(CallbackSink(seen.append), PRODUCER).publish(
        JobSightingV1, [sighting(1)], partition=PARTITION
    )
    assert seen[0].records[0]["job_key"] == f"{1:064x}"


def test_limits_must_be_positive():
    with pytest.raises(ValueError, match="positive"):
        Publisher(MemorySink(), PRODUCER, max_records=0)
