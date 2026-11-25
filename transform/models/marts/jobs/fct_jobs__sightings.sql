-- Sighting grain fact: when each posting was observed, and through which listing.

select
    sightings.sighting_id,
    listings.posting_id,
    sightings.job_key,
    sightings.run_id,
    sightings.source,
    sightings.seen_at
from {{ ref('stg_jobs__sightings') }} as sightings
inner join {{ ref('int_jobs__fingerprinted') }} as listings using (job_key)
