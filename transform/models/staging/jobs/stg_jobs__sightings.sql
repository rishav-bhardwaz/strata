-- Every time a job was seen, at (job_key, run_id) grain. A full posting is
-- also a sighting, so both contracts feed this model.

with sightings as (

    select job_key, source, run_id, seen_at
    from {{ source('raw', 'jobs__sighting_v1') }}

),

postings as (

    select job_key, source, run_id, scraped_at as seen_at
    from {{ source('raw', 'jobs__posting_v1') }}

),

unioned as (

    select * from sightings
    union all
    select * from postings

)

select
    {{ hash_key(['job_key', 'run_id']) }} as sighting_id,
    job_key,
    run_id,
    min(source)  as source,
    min(seen_at) as seen_at
from unioned
group by job_key, run_id
