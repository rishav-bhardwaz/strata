import datetime as dt
import hashlib

NOW = dt.datetime(2026, 11, 23, 14, 0, tzinfo=dt.UTC)


def job_key(n: int) -> str:
    return hashlib.sha256(f"job-{n}".encode()).hexdigest()


def posting(n: int = 1, **overrides):
    record = {
        "job_key": job_key(n),
        "source": "greenhouse",
        "source_family": "ats",
        "external_id": str(n),
        "url": f"https://boards.greenhouse.io/acme/jobs/{n}",
        "title": f"Engineer {n}",
        "company": "Acme",
        "locations": ["Pune, MH"],
        "country": "IN",
        "skills": ["python", "sql"],
        "scraped_at": NOW,
        "run_id": "run-1",
        "unit_id": "unit-1",
        "attributes": {"department": "Engineering"},
    }
    record.update(overrides)
    return record
