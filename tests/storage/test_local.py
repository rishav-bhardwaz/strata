import pytest

from strata.errors import StorageError
from strata.storage.local import LocalStorage


def test_put_get_exists_list(tmp_path):
    storage = LocalStorage(tmp_path)
    uri = storage.put("landing/a/1.json.gz", b"one")
    storage.put("landing/b/2.json.gz", b"two")
    storage.put("indexes/x.bin", b"idx")

    assert uri == f"{tmp_path.as_uri()}/landing/a/1.json.gz"
    assert storage.get("landing/a/1.json.gz") == b"one"
    assert storage.exists("landing/b/2.json.gz")
    assert not storage.exists("landing/c.json")
    assert list(storage.list("landing/")) == ["landing/a/1.json.gz", "landing/b/2.json.gz"]


def test_overwrite_is_atomic_replace(tmp_path):
    storage = LocalStorage(tmp_path)
    storage.put("k", b"v1")
    storage.put("k", b"v2")
    assert storage.get("k") == b"v2"
    assert [p.name for p in tmp_path.iterdir()] == ["k"]


@pytest.mark.parametrize("key", ["../escape", "/abs", "a//b", "a/./b", "", "sp ace"])
def test_unsafe_keys_are_rejected(tmp_path, key):
    with pytest.raises(StorageError):
        LocalStorage(tmp_path).put(key, b"x")


def test_missing_object_raises(tmp_path):
    with pytest.raises(StorageError):
        LocalStorage(tmp_path).get("nope")


def test_list_on_missing_root_is_empty(tmp_path):
    assert list(LocalStorage(tmp_path / "missing").list()) == []
