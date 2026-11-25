-- Per source, per run: is this source healthy?
--
-- A single run cannot tell "no jobs today" from "the site quietly served us an
-- empty page" - both are a clean zero. History can: a source that usually
-- finds dozens of listings and suddenly finds none is almost certainly being
-- blocked. This model is the warehouse-side check that catches it.

with outcomes as (

    select * from {{ ref('stg_ops__unit_outcomes') }}

),

per_run as (

    select
        source,
        run_id,
        min(started_at)                                             as run_started_at,
        count(*)                                                    as units,
        sum(listings_found)                                         as listings_found,
        sum(listings_new)                                           as listings_new,
        sum(requests_made)                                          as requests_made,
        sum(http_429_count)                                         as http_429_count,
        sum(case when status = 'BLOCKED' then 1 else 0 end)         as blocked_units,
        sum(case when status = 'FAILED' then 1 else 0 end)          as failed_units,
        sum(case when status = 'EMPTY' then 1 else 0 end)           as empty_units
    from outcomes
    group by source, run_id

),

baselined as (

    select
        *,
        avg(listings_found) over baseline   as baseline_listings,
        count(*) over baseline              as baseline_runs
    from per_run
    window baseline as (
        partition by source
        order by run_started_at
        rows between {{ var('health_baseline_runs') }} preceding and 1 preceding
    )

)

select
    {{ hash_key(['source', 'run_id']) }} as source_run_id,
    source,
    run_id,
    run_started_at,
    units,
    listings_found,
    listings_new,
    requests_made,
    http_429_count,
    blocked_units,
    failed_units,
    empty_units,
    round(cast(baseline_listings as numeric), 1) as baseline_listings,
    baseline_runs,
    case
        when blocked_units > 0 then 'blocked'
        when failed_units = units then 'failing'
        when baseline_runs >= {{ var('health_min_baseline_runs') }}
             and listings_found = 0 and baseline_listings >= 10 then 'suspected_silent_block'
        when baseline_runs >= {{ var('health_min_baseline_runs') }}
             and listings_found < 0.25 * baseline_listings then 'volume_drop'
        when failed_units > 0 then 'degraded'
        else 'healthy'
    end as health
from baselined
