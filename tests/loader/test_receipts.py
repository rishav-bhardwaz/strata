import datetime as dt

from strata.loader.receipts import ReceiptStatus, ReceiptStore

NOW = dt.datetime(2026, 11, 22, tzinfo=dt.UTC)


def test_record_and_query(warehouse):
    store = ReceiptStore(warehouse)
    assert not store.exists("b1")
    store.record(
        batch_id="b1",
        contract="jobs.posting@v1",
        status=ReceiptStatus.LOADED,
        record_count=3,
        loaded_at=NOW,
        partition={"run_id": "r"},
        object_uri="file:///x/b1.json.gz",
    )
    store.record(
        batch_id="b2",
        contract="jobs.posting@v1",
        status=ReceiptStatus.REJECTED,
        record_count=1,
        loaded_at=NOW,
        detail="bad",
    )
    assert store.exists("b1")
    assert store.known_object_uris() == {"file:///x/b1.json.gz"}
    assert store.counts_by_batch("jobs.posting@v1") == {"b1": 3}
