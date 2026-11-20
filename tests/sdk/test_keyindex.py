import pytest

from strata.contracts.jobs import JobPostingV1
from strata.sdk.keyindex import KeyIndex, KeyIndexReader
from strata.storage.local import LocalStorage


def test_membership():
    index = KeyIndex.from_keys(["a", "b"])
    assert "a" in index
    assert "c" not in index
    assert 42 not in index
    assert len(index) == 2


def test_round_trip_is_exact_and_deterministic():
    keys = [f"key-{i}" for i in range(1000)]
    index = KeyIndex.from_keys(keys)
    restored = KeyIndex.loads(index.dumps())
    assert all(k in restored for k in keys)
    assert "key-1000" not in restored
    assert index.dumps() == KeyIndex.from_keys(reversed(keys)).dumps()


def test_corrupt_payloads_are_rejected():
    import gzip

    with pytest.raises(ValueError, match="not a strata key index"):
        KeyIndex.loads(gzip.compress(b"nope"))
    good = gzip.decompress(KeyIndex.from_keys(["a"]).dumps())
    with pytest.raises(ValueError, match="truncated"):
        KeyIndex.loads(gzip.compress(good[:-1]))


def test_reader_treats_missing_index_as_empty(tmp_path):
    assert len(KeyIndexReader(LocalStorage(tmp_path)).load(JobPostingV1)) == 0


def test_reader_loads_published_index(tmp_path):
    storage = LocalStorage(tmp_path)
    storage.put(KeyIndex.object_key(JobPostingV1), KeyIndex.from_keys(["k"]).dumps())
    assert "k" in KeyIndexReader(storage).load(JobPostingV1)
    assert KeyIndex.object_key(JobPostingV1) == "indexes/jobs.posting/v1/keys.bin.gz"
