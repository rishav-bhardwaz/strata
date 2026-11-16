import datetime as dt

import pytest
from pydantic import ValidationError

from strata.contracts.jobs import JobPostingV1, JobSightingV1

KEY = "a" * 64
NOW = dt.datetime(2026, 12, 1, 9, tzinfo=dt.UTC)


def posting(**overrides):
    base = {
        "job_key": KEY,
        "source": "greenhouse",
        "source_family": "ats",
        "url": "https://boards.greenhouse.io/acme/jobs/1",
        "title": "Site Engineer",
        "scraped_at": NOW,
        "run_id": "run-1",
        "unit_id": "unit-1",
    }
    return JobPostingV1(**{**base, **overrides})


def test_minimal_posting_is_valid():
    record = posting().to_record()
    assert record["locations"] == []
    assert record["attributes"] == {}


@pytest.mark.parametrize(
    "overrides",
    [
        {"job_key": "not-a-hash"},
        {"source_family": "rss"},
        {"salary_min": 10, "salary_max": 5},
        {"experience_min_years": 8, "experience_max_years": 2},
        {"country": "IND"},
        {"title": ""},
    ],
)
def test_invalid_postings_are_rejected(overrides):
    with pytest.raises(ValidationError):
        posting(**overrides)


def test_rescrape_with_same_content_has_same_hash():
    first = posting().to_record()
    again = posting(scraped_at=NOW + dt.timedelta(hours=6), run_id="run-2").to_record()
    assert JobPostingV1.record_hash(first) == JobPostingV1.record_hash(again)


def test_sighting_key_is_composite():
    sighting = JobSightingV1(job_key=KEY, source="x", run_id="r", unit_id="u", seen_at=NOW)
    assert JobSightingV1.business_key(sighting.to_record()) == f"{KEY}|r"
