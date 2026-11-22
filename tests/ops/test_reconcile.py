import dataclasses

from strata.contracts.jobs import JobPostingV1
from strata.loader import Loader
from strata.ops.reconcile import IssueKind, reconcile
from strata.sdk import LandingSink, MemorySink, Producer, Publisher
from strata.storage.local import LocalStorage
from tests.factories import posting

PRODUCER = Producer("trawl", "0.1.0")


def land(storage, rows, run):
    Publisher(LandingSink(storage), PRODUCER).publish(JobPostingV1, rows, partition={"run_id": run})


def kinds(report):
    return sorted(issue.kind for issue in report.issues)


def test_in_sync_after_load(warehouse, tmp_path):
    storage = LocalStorage(tmp_path)
    land(storage, [posting(1), posting(2)], "r1")
    Loader(warehouse).load_storage(storage)
    report = reconcile(warehouse, storage)
    assert report.ok, report.issues
    assert (report.objects, report.receipts) == (1, 1)


def test_unloaded_object_is_missing(warehouse, tmp_path):
    storage = LocalStorage(tmp_path)
    land(storage, [posting(1)], "r1")
    report = reconcile(warehouse, storage)
    assert not report.ok
    assert kinds(report) == [IssueKind.MISSING]


def test_deleted_rows_show_as_partial(warehouse, tmp_path):
    storage = LocalStorage(tmp_path)
    land(storage, [posting(1), posting(2)], "r1")
    Loader(warehouse).load_storage(storage)
    warehouse.execute("DELETE FROM raw.jobs__posting_v1 WHERE title = 'Engineer 1'")
    assert kinds(reconcile(warehouse, storage)) == [IssueKind.PARTIAL]


def test_rows_without_receipt_are_orphans(warehouse, tmp_path):
    storage = LocalStorage(tmp_path)
    land(storage, [posting(1)], "r1")
    Loader(warehouse).load_storage(storage)
    warehouse.execute("DELETE FROM meta.batch_receipts")
    assert kinds(reconcile(warehouse, storage)) == [IssueKind.MISSING, IssueKind.ORPHAN]


def test_rejections_are_warnings(warehouse, tmp_path):
    sink = MemorySink()
    Publisher(sink, PRODUCER).publish(JobPostingV1, [posting(1)], partition={"run_id": "r"})
    batch = sink.batches[0]
    broken = dataclasses.replace(batch, record_hashes=("0" * 64,))
    Loader(warehouse).load_batch(broken)
    report = reconcile(warehouse, LocalStorage(tmp_path))
    assert report.ok
    assert kinds(report) == [IssueKind.REJECTED]
