from strata.contracts.jobs import JobPostingV1, JobSightingV1
from strata.loader import Loader
from strata.ops.index import build_key_index, publish_key_index
from strata.sdk import KeyIndexReader, MemorySink, Producer, Publisher
from strata.storage.local import LocalStorage
from tests.factories import NOW, job_key, posting


def test_index_reflects_loaded_keys(warehouse, tmp_path):
    sink = MemorySink()
    publisher = Publisher(sink, Producer("trawl", "0.1.0"))
    publisher.publish(JobPostingV1, [posting(1), posting(2)], partition={"run_id": "r"})
    publisher.publish(
        JobSightingV1,
        [{"job_key": job_key(1), "source": "x", "run_id": "r2", "unit_id": "u", "seen_at": NOW}],
        partition={"run_id": "r2"},
    )
    loader = Loader(warehouse)
    for batch in sink.batches:
        loader.load_batch(batch)

    storage = LocalStorage(tmp_path)
    published = publish_key_index(warehouse, storage, JobPostingV1)
    assert published.keys == 2
    index = KeyIndexReader(storage).load(JobPostingV1)
    assert job_key(1) in index
    assert job_key(3) not in index

    composite = build_key_index(warehouse, JobSightingV1)
    assert f"{job_key(1)}|r2" in composite


def test_missing_table_publishes_an_empty_index(warehouse, tmp_path):
    assert publish_key_index(warehouse, LocalStorage(tmp_path), JobPostingV1).keys == 0
