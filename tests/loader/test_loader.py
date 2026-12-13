import gzip

from strata.contracts.base import Contract, ContractSpec
from strata.contracts.jobs import JobPostingV1
from strata.contracts.registry import ContractRegistry, default_registry
from strata.loader import Loader, LoadStatus
from strata.sdk import LandingSink, MemorySink, Producer, Publisher
from strata.sdk.envelope import Batch
from strata.storage.local import LocalStorage
from tests.factories import NOW, posting

PRODUCER = Producer("trawl", "0.1.0")


def publish(sink, rows, **partition):
    return Publisher(sink, PRODUCER).publish(
        JobPostingV1, rows, partition=partition or {"run_id": "run-1", "unit_id": "unit-1"}
    )


def batches(rows):
    sink = MemorySink()
    publish(sink, rows)
    return sink.batches


def raw_count(warehouse):
    return warehouse.scalar("SELECT count(*) FROM raw.jobs__posting_v1")


def test_loads_rows_and_system_columns(warehouse):
    loader = Loader(warehouse, clock=lambda: NOW)
    (batch,) = batches([posting(1), posting(2)])
    result = loader.load_batch(batch)

    assert (result.status, result.rows) == (LoadStatus.LOADED, 2)
    assert raw_count(warehouse) == 2
    row = warehouse.query(
        "SELECT title, _batch_id, _producer FROM raw.jobs__posting_v1 ORDER BY title LIMIT 1"
    )[0]
    assert row == ("Engineer 1", batch.batch_id, "trawl/0.1.0")


def test_second_delivery_is_a_duplicate(warehouse):
    loader = Loader(warehouse)
    (batch,) = batches([posting(1)])
    loader.load_batch(batch)
    assert loader.load_batch(batch).status is LoadStatus.DUPLICATE
    assert raw_count(warehouse) == 1


def test_json_columns_round_trip(warehouse):
    Loader(warehouse).load_batch(batches([posting(1)])[0])
    skills, attributes = warehouse.query("SELECT skills, attributes FROM raw.jobs__posting_v1")[0]
    import json

    as_json = lambda v: v if isinstance(v, (list, dict)) else json.loads(v)  # noqa: E731
    assert as_json(skills) == ["python", "sql"]
    assert as_json(attributes) == {"department": "Engineering"}


def test_tampered_records_reject_the_whole_batch(warehouse):
    (batch,) = batches([posting(1), posting(2)])
    tampered = Batch(
        contract=batch.contract,
        producer=batch.producer,
        partition=batch.partition,
        sequence=batch.sequence,
        records=({**batch.records[0], "title": "Changed"}, batch.records[1]),
        record_hashes=batch.record_hashes,
        produced_at=batch.produced_at,
    )
    loader = Loader(warehouse)
    result = loader.load_batch(tampered)
    assert result.status is LoadStatus.REJECTED
    assert "hash does not match" in result.detail
    assert loader.load_batch(tampered).status is LoadStatus.DUPLICATE  # judged once
    assert warehouse.existing_columns("raw", "jobs__posting_v1") == {}


def test_unknown_contract_is_rejected(warehouse):
    (batch,) = batches([posting(1)])
    result = Loader(warehouse, registry=ContractRegistry()).load_batch(batch)
    assert result.status is LoadStatus.REJECTED
    assert "no contract named" in result.detail


def test_load_storage_skips_known_objects_and_survives_corruption(warehouse, tmp_path):
    storage = LocalStorage(tmp_path)
    publish(LandingSink(storage), [posting(1)], run_id="a", unit_id="u")
    publish(LandingSink(storage), [posting(2)], run_id="b", unit_id="u")
    storage.put("landing/jobs.posting/v1/dt=2026-11-23/broken.json.gz", gzip.compress(b"{"))
    storage.put("landing/README.txt", b"ignored")

    loader = Loader(warehouse)
    first = loader.load_storage(storage)
    assert (first.loaded, first.rejected, first.rows) == (2, 1, 2)
    second = loader.load_storage(storage)
    assert second.results == []  # everything was already receipted
    assert raw_count(warehouse) == 2


def test_contract_growth_evolves_the_table(warehouse):
    Loader(warehouse).load_batch(batches([posting(1)])[0])

    class GrownPosting(JobPostingV1):
        spec = JobPostingV1.spec
        seniority: str | None = None

    registry = ContractRegistry(
        [c for c in default_registry() if c is not JobPostingV1] + [GrownPosting]
    )
    sink = MemorySink()
    Publisher(sink, PRODUCER).publish(
        GrownPosting, [{**posting(2), "seniority": "senior"}], partition={"run_id": "r2"}
    )
    assert (
        Loader(warehouse, registry=registry).load_batch(sink.batches[0]).status is LoadStatus.LOADED
    )
    assert warehouse.query(
        "SELECT seniority FROM raw.jobs__posting_v1 WHERE seniority IS NOT NULL"
    ) == [("senior",)]


def test_custom_contracts_work_end_to_end(warehouse):
    class Ping(Contract):
        spec = ContractSpec(name="test.ping", version=1, key=("id",))
        id: str

    sink = MemorySink()
    Publisher(sink, PRODUCER).publish(Ping, [{"id": "x"}], partition={})
    Loader(warehouse, registry=ContractRegistry([Ping])).load_batch(sink.batches[0])
    assert warehouse.scalar("SELECT id FROM raw.test__ping_v1") == "x"


def test_every_registered_contract_has_a_table_before_its_first_batch(warehouse, tmp_path):
    """dbt selects from every contract's raw table; a first run without sightings must not break it."""
    from strata.contracts import default_registry
    from strata.storage.local import LocalStorage

    Loader(warehouse).load_storage(LocalStorage(tmp_path))  # nothing landed yet
    for contract in default_registry():
        assert warehouse.scalar(f"SELECT count(*) FROM raw.{contract.spec.table}") == 0
