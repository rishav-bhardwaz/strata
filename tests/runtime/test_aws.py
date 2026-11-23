from strata.contracts.jobs import JobPostingV1
from strata.runtime import aws
from strata.sdk import LandingSink, Producer, Publisher
from strata.storage.local import LocalStorage
from tests.factories import posting


def test_handler_runs_the_cycle(tmp_path, monkeypatch):
    landing = tmp_path / "landing"
    Publisher(LandingSink(LocalStorage(landing)), Producer("trawl", "0.1.0")).publish(
        JobPostingV1, [posting(1)], partition={"run_id": "r"}
    )
    monkeypatch.setenv("STRATA_WAREHOUSE_URL", f"duckdb://{tmp_path / 'w.duckdb'}")
    monkeypatch.setenv("STRATA_LANDING_URI", landing.as_uri())

    result = aws.handler({})
    assert result["loaded"] == 1
    assert result["indexes"]["jobs.posting@v1"] == 1
    assert result["in_sync"] is True


def test_secret_is_cached_with_ttl(monkeypatch):
    calls = []

    class FakeSecrets:
        def get_secret_value(self, SecretId):  # noqa: N803
            calls.append(SecretId)
            return {"SecretString": '{"url": "postgresql://u:p@h/db"}'}

    import boto3

    monkeypatch.delenv("STRATA_WAREHOUSE_URL", raising=False)
    monkeypatch.setenv("STRATA_WAREHOUSE_SECRET_ARN", "arn:secret")
    monkeypatch.setattr(boto3, "client", lambda _name: FakeSecrets())
    aws._secret_cache.clear()

    assert aws._warehouse_url() == "postgresql://u:p@h/db"
    assert aws._warehouse_url() == "postgresql://u:p@h/db"
    assert calls == ["arn:secret"]
