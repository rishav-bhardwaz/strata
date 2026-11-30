"""Generate a realistic demo dataset through the real producer path.

    uv run python scripts/demo.py --landing .landing
    uv run strata sync -w duckdb:///$PWD/warehouse.duckdb -l file://$PWD/.landing
    (cd transform && STRATA_DUCKDB_PATH=../warehouse.duckdb uv run dbt build --profiles-dir .)

Ten scheduled runs over three sources. The same jobs appear on a board and on
the employer's ATS (so the marts have something to deduplicate), jobs come
and go, and on the last run LinkedIn returns nothing without an error - the
silent block `mart_ops__source_health` exists to catch.
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import random
from pathlib import Path

from strata.contracts.jobs import JobPostingV1, JobSightingV1
from strata.contracts.ops import UnitOutcomeV1
from strata.sdk import LandingSink, Producer, Publisher
from strata.storage.local import LocalStorage

COMPANIES = ["Acme Infra", "Larsen Build", "Tata Projects", "Shapoorji", "Godrej Works"]
TITLES = [
    "Site Engineer",
    "Project Manager",
    "Quantity Surveyor",
    "Planning Engineer",
    "BIM Coordinator",
]
CITIES = [
    "Pune, Maharashtra",
    "Mumbai, Maharashtra",
    "Bengaluru, Karnataka",
    "Hyderabad, Telangana",
]
SOURCES = {"linkedin": "board", "naukri": "board", "greenhouse": "ats"}


def key(source: str, ident: str) -> str:
    return hashlib.sha256(f"{source}|{ident}".encode()).hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--landing", type=Path, default=Path(".landing"))
    parser.add_argument("--runs", type=int, default=10)
    parser.add_argument("--seed", type=int, default=7)
    args = parser.parse_args()

    rng = random.Random(args.seed)
    publisher = Publisher(
        LandingSink(LocalStorage(args.landing.resolve())), Producer("demo", "0.1.0")
    )
    catalogue = [
        (title, company, city)
        for title in TITLES
        for company in COMPANIES
        for city in CITIES
        if rng.random() < 0.35
    ]
    known: set[str] = set()
    start = dt.datetime(2026, 11, 1, 2, 0, tzinfo=dt.UTC)

    for run in range(args.runs):
        run_id = f"run-{run:03d}"
        at = start + dt.timedelta(days=run)
        live = [job for i, job in enumerate(catalogue) if (i + run) % 7 != 0]
        for source, family in SOURCES.items():
            silent_block = source == "linkedin" and run == args.runs - 1
            listed = [] if silent_block else [j for j in live if rng.random() < 0.6]
            unit_id = f"{source}-unit"
            postings, sightings = [], []
            for title, company, city in listed:
                ident = f"{title}|{company}|{city}"
                job_key = key(source, ident)
                if job_key in known:
                    sightings.append(
                        {
                            "job_key": job_key,
                            "source": source,
                            "run_id": run_id,
                            "unit_id": unit_id,
                            "seen_at": at,
                        }
                    )
                    continue
                known.add(job_key)
                low = rng.choice([4, 6, 8, 10]) * 100_000
                postings.append(
                    {
                        "job_key": job_key,
                        "source": source,
                        "source_family": family,
                        "external_id": job_key[:10],
                        "url": f"https://{source}.example/jobs/{job_key[:10]}",
                        "title": title,
                        "company": company,
                        "locations": [city],
                        "country": "IN",
                        "employment_type": "full_time",
                        "salary_min": low,
                        "salary_max": low * 1.5,
                        "salary_currency": "INR",
                        "salary_period": "year",
                        "description": None if family == "board" else f"{title} at {company}.",
                        "skills": rng.sample(["autocad", "primavera", "revit", "excel", "sap"], 2),
                        "scraped_at": at,
                        "run_id": run_id,
                        "unit_id": unit_id,
                    }
                )
            partition = {"run_id": run_id, "unit_id": unit_id}
            publisher.publish(JobPostingV1, postings, partition=partition)
            publisher.publish(JobSightingV1, sightings, partition=partition)
            publisher.publish(
                UnitOutcomeV1,
                [
                    {
                        "run_id": run_id,
                        "unit_id": unit_id,
                        "producer": "demo",
                        "producer_version": "0.1.0",
                        "source": source,
                        "kind": "search",
                        "label": f"{source} demo search",
                        "status": "SUCCESS" if listed else "EMPTY",
                        "pages_fetched": 2,
                        "requests_made": 2,
                        "listings_found": len(listed),
                        "listings_new": len(postings),
                        "listings_known": len(sightings),
                        "started_at": at,
                        "finished_at": at + dt.timedelta(seconds=40),
                        "duration_ms": 40_000,
                    }
                ],
                partition=partition,
            )

    print(f"{args.runs} runs, {len(known)} distinct listings -> {args.landing}")


if __name__ == "__main__":
    main()
