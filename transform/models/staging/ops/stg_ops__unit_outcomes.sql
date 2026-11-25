-- Latest report per (run, unit): a redelivered unit may report twice.

with ranked as (

    select
        *,
        row_number() over (
            partition by run_id, unit_id
            order by finished_at desc, _loaded_at desc
        ) as report_rank
    from {{ source('raw', 'ops__unit_outcome_v1') }}

)

select
    {{ hash_key(['run_id', 'unit_id']) }} as outcome_id,
    run_id,
    unit_id,
    producer,
    producer_version,
    source,
    kind,
    label,
    status,
    stop_reason,
    pages_fetched,
    requests_made,
    listings_found,
    listings_new,
    listings_known,
    details_fetched,
    http_429_count,
    blocked_reason,
    error,
    started_at,
    finished_at,
    duration_ms
from ranked
where report_rank = 1
