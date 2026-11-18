import pytest

from strata.errors import StorageError
from strata.storage import open_storage
from strata.storage.local import LocalStorage
from strata.storage.s3 import S3Storage


def test_bare_absolute_path_is_local(tmp_path):
    storage = open_storage(str(tmp_path))
    assert isinstance(storage, LocalStorage)
    assert storage.root == tmp_path


def test_file_uri_is_local(tmp_path):
    assert isinstance(open_storage(tmp_path.as_uri()), LocalStorage)


def test_s3_uri():
    storage = open_storage("s3://lake/strata/dev")
    assert isinstance(storage, S3Storage)
    assert (storage.bucket, storage.prefix) == ("lake", "strata/dev")


@pytest.mark.parametrize("uri", ["relative/path", "gopher://x"])
def test_unusable_uris(uri):
    with pytest.raises(StorageError):
        open_storage(uri)
