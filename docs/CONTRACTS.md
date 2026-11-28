# Contracts

A contract is a pydantic model with a `spec`:

```python
from strata.contracts import Contract, ContractSpec

class InvoiceV1(Contract):
    spec = ContractSpec(
        name="billing.invoice",        # <domain>.<entity>, snake_case
        version=1,
        key=("invoice_id",),           # business key, never nullable
        event_time="issued_at",        # optional; must be a timestamp
        volatile=("fetched_at",),      # excluded from the record hash
        owner="billing-sync",
        description="An issued invoice.",
    )

    invoice_id: str
    amount: float
    currency: str | None = None
    lines: list[str] = []
    issued_at: dt.datetime
    fetched_at: dt.datetime
```

Columns are derived from annotations into logical types:

| Python | logical | DuckDB | Postgres |
|---|---|---|---|
| `str`, `Literal[...]`, `StrEnum` | string | VARCHAR | TEXT |
| `int` | integer | BIGINT | BIGINT |
| `float` | float | DOUBLE | DOUBLE PRECISION |
| `bool` | boolean | BOOLEAN | BOOLEAN |
| `date` | date | DATE | DATE |
| `datetime` | timestamp | TIMESTAMPTZ | TIMESTAMPTZ |
| `list[str]` | string_list | JSON | JSONB |
| `dict[...]`, other lists | json | JSON | JSONB |

`X | None` makes a column nullable. Unions of two real types are refused.

## Volatile fields and the record hash

`record_hash` is a sha256 of the canonical JSON of a record *minus* its
volatile fields. For a scraped listing, `scraped_at` and `run_id` change on
every observation while the listing does not - so they are volatile, and two
observations of an unchanged listing hash the same. Staging uses this to count
`content_versions`.

## Versioning rules

A published version is frozen except for one kind of change:

| change | allowed within a version? |
|---|---|
| add a nullable field | yes - raw gains the column on the next load |
| make a required field nullable | yes |
| add a required field | **no** |
| remove or rename a field | **no** |
| change a field's type | **no** |
| make a nullable field required | **no** |
| change the key or event time | **no** |

Anything marked "no" needs a new version: a new class with `version=2`, which
gets its own raw table (`raw.billing__invoice_v2`). Keep `V1` installed for as
long as anyone produces it; the lock refuses to forget a published version.

## The lock

```bash
uv run strata contracts check   # CI: fails on a breaking change to a locked version
uv run strata contracts lock    # record new versions / compatible growth
```

`check` reports three things: **violations** (breaking changes - exit 1),
**unlocked** contracts (new, not yet published) and **evolved** ones
(compatible growth not yet recorded). Commit `contracts.lock.json` with the
contract change that caused it, so review sees both.
