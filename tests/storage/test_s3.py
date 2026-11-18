import io

import pytest

from strata.errors import StorageError
from strata.storage.s3 import S3Storage


class FakeS3:
    """Just enough of the boto3 S3 client surface."""

    class exceptions:  # noqa: N801 - mirrors boto3
        class NoSuchKey(Exception):
            pass

    def __init__(self):
        self.objects = {}

    def put_object(self, Bucket, Key, Body):  # noqa: N803
        self.objects[(Bucket, Key)] = Body

    def get_object(self, Bucket, Key):  # noqa: N803
        if (Bucket, Key) not in self.objects:
            raise self.exceptions.NoSuchKey()
        return {"Body": io.BytesIO(self.objects[(Bucket, Key)])}

    def list_objects_v2(self, Bucket, Prefix, MaxKeys=1000):  # noqa: N803
        keys = sorted(k for b, k in self.objects if b == Bucket and k.startswith(Prefix))
        return {"Contents": [{"Key": k} for k in keys[:MaxKeys]]}

    def get_paginator(self, _name):
        fake = self

        class Paginator:
            def paginate(self, Bucket, Prefix):  # noqa: N803
                yield fake.list_objects_v2(Bucket, Prefix)

        return Paginator()


def test_prefixed_bucket_round_trip():
    fake = FakeS3()
    storage = S3Storage("lake", "strata/dev", client=fake)
    uri = storage.put("landing/a.json.gz", b"x")

    assert uri == "s3://lake/strata/dev/landing/a.json.gz"
    assert ("lake", "strata/dev/landing/a.json.gz") in fake.objects
    assert storage.get("landing/a.json.gz") == b"x"
    assert storage.exists("landing/a.json.gz")
    assert not storage.exists("landing/a.json")
    assert list(storage.list("landing/")) == ["landing/a.json.gz"]


def test_missing_object_is_a_storage_error():
    with pytest.raises(StorageError):
        S3Storage("lake", client=FakeS3()).get("nope")


def test_bucket_is_required():
    with pytest.raises(StorageError):
        S3Storage("")
