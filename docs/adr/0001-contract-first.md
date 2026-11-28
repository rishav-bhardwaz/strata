# 1. Contracts are code, and published versions are frozen

Status: accepted

## Context

Warehouses that infer schemas from incoming data drift silently: a producer
renames a field, a column stops being populated, and the first symptom is a
wrong dashboard weeks later. Pipelines that let any column appear on any load
also make "what is the schema of this table?" unanswerable.

## Decision

Every dataset is declared as a typed contract class with a name, an integer
version, a business key and an event time. Published versions are recorded in
`contracts.lock.json`; CI rejects any change to a locked version other than
adding nullable fields. Breaking changes get a new version and a new raw table.

## Consequences

- Schema changes become reviewable diffs of Python and of the lock file.
- Producers and the warehouse share one definition, so validation happens on
  both sides with identical rules.
- A breaking change costs a version bump and a union in staging. That cost is
  intended: it is what makes breaking changes deliberate.
