-- One row per real-world job posting, merged across every source that listed it.

with listings as (

    select * from {{ ref('int_jobs__fingerprinted') }}

),

sightings as (

    select * from {{ ref('stg_jobs__sightings') }}

),

newest as (

    select max(seen_at) as newest_seen_at from sightings

),

representative as (

    select *
    from (
        select
            listings.*,
            row_number() over (
                partition by posting_id
                order by source_preference, has_description desc, last_scraped_at desc, job_key
            ) as pick
        from listings
    ) ranked
    where pick = 1

),

seen as (

    select
        listings.posting_id,
        count(distinct listings.job_key)                                  as listing_count,
        count(distinct listings.source)                                   as source_count,
        string_agg(distinct listings.source, ',' order by listings.source) as sources,
        min(sightings.seen_at)                                            as first_seen_at,
        max(sightings.seen_at)                                            as last_seen_at,
        count(distinct sightings.run_id)                                  as times_seen
    from listings
    inner join sightings on sightings.job_key = listings.job_key
    group by listings.posting_id

)

select
    representative.posting_id,
    representative.company_id,
    representative.job_key        as representative_job_key,
    representative.title,
    representative.company,
    representative.primary_location,
    representative.country,
    representative.work_mode,
    representative.employment_type,
    representative.experience_min_years,
    representative.experience_max_years,
    representative.salary_min,
    representative.salary_max,
    representative.salary_currency,
    representative.salary_period,
    representative.skills_text,
    representative.url,
    representative.apply_url,
    representative.description,
    representative.posted_at,
    seen.listing_count,
    seen.source_count,
    seen.sources,
    seen.first_seen_at,
    seen.last_seen_at,
    seen.times_seen,
    seen.last_seen_at >= {{ days_ago('newest.newest_seen_at', var('active_window_days')) }} as is_active
from representative
inner join seen using (posting_id)
cross join newest
