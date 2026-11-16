"""The `jobs` domain.

`jobs.posting` carries a full listing and is published the first time a
producer sees a job (or when its content changed). `jobs.sighting` is the
lightweight "still there" signal published for jobs the producer already
knows about, so a re-scrape costs a key and a timestamp instead of a full
description. The warehouse merges both into first/last-seen history.
"""

from __future__ import annotations

import datetime as dt
from typing import Any, Literal, Self

from pydantic import Field, model_validator

from strata.contracts.base import Contract, ContractSpec

SourceFamily = Literal["board", "ats", "web"]
WorkMode = Literal["remote", "hybrid", "onsite"]
EmploymentType = Literal["full_time", "part_time", "contract", "internship", "temporary"]
SalaryPeriod = Literal["hour", "day", "week", "month", "year"]

JOB_KEY_PATTERN = r"^[0-9a-f]{64}$"


class JobPostingV1(Contract):
    spec = ContractSpec(
        name="jobs.posting",
        version=1,
        key=("job_key",),
        event_time="scraped_at",
        volatile=("scraped_at", "run_id", "unit_id", "search_term", "search_location"),
        owner="trawl",
        description="One job listing as observed on one source.",
    )

    job_key: str = Field(pattern=JOB_KEY_PATTERN, description="sha256(source | canonical id)")
    source: str = Field(min_length=1, description="Producer-side source plugin id")
    source_family: SourceFamily
    external_id: str | None = Field(default=None, description="The source's own id")
    url: str = Field(min_length=8, description="Canonical listing URL")
    apply_url: str | None = None
    title: str = Field(min_length=1, max_length=500)
    company: str | None = None
    company_domain: str | None = None
    locations: list[str] = Field(default_factory=list)
    country: str | None = Field(default=None, min_length=2, max_length=2, description="ISO 3166-1")
    work_mode: WorkMode | None = None
    employment_type: EmploymentType | None = None
    experience_min_years: float | None = Field(default=None, ge=0, le=60)
    experience_max_years: float | None = Field(default=None, ge=0, le=60)
    salary_min: float | None = Field(default=None, ge=0)
    salary_max: float | None = Field(default=None, ge=0)
    salary_currency: str | None = Field(default=None, min_length=3, max_length=3)
    salary_period: SalaryPeriod | None = None
    salary_text: str | None = None
    description: str | None = Field(default=None, max_length=60_000)
    skills: list[str] = Field(default_factory=list)
    posted_at: dt.date | None = None
    scraped_at: dt.datetime
    run_id: str = Field(min_length=1)
    unit_id: str = Field(min_length=1)
    search_term: str | None = None
    search_location: str | None = None
    attributes: dict[str, Any] = Field(
        default_factory=dict, description="Source-specific fields without a column yet"
    )

    @model_validator(mode="after")
    def _ranges_are_ordered(self) -> Self:
        pairs = (
            ("experience_min_years", "experience_max_years"),
            ("salary_min", "salary_max"),
        )
        for low_name, high_name in pairs:
            low, high = getattr(self, low_name), getattr(self, high_name)
            if low is not None and high is not None and low > high:
                raise ValueError(f"{low_name} ({low}) is greater than {high_name} ({high})")
        return self


class JobSightingV1(Contract):
    spec = ContractSpec(
        name="jobs.sighting",
        version=1,
        key=("job_key", "run_id"),
        event_time="seen_at",
        owner="trawl",
        description="A job the producer already knew about was seen again.",
    )

    job_key: str = Field(pattern=JOB_KEY_PATTERN)
    source: str = Field(min_length=1)
    run_id: str = Field(min_length=1)
    unit_id: str = Field(min_length=1)
    seen_at: dt.datetime


CONTRACTS = (JobPostingV1, JobSightingV1)
