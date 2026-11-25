-- One row per job_key: the latest observed version of each listing, plus its
-- observation history. Raw is append-only, so every re-scrape is a new row;
-- this is where that history is collapsed.

with source as (

    select * from {{ source('raw', 'jobs__posting_v1') }}

),

history as (

    select
        job_key,
        min(scraped_at)                as first_scraped_at,
        max(scraped_at)                as last_scraped_at,
        count(*)                       as observations,
        count(distinct _record_hash)   as content_versions
    from source
    group by job_key

),

latest as (

    select *
    from (
        select
            source.*,
            row_number() over (
                partition by job_key
                order by scraped_at desc, _loaded_at desc, _record_hash
            ) as recency_rank
        from source
    ) ranked
    where recency_rank = 1

)

select
    latest.job_key,
    latest.source,
    latest.source_family,
    latest.external_id,
    latest.url,
    latest.apply_url,
    latest.title,
    latest.company,
    latest.company_domain,
    latest.locations,
    {{ json_array_first('latest.locations') }}         as primary_location,
    {{ json_array_length('latest.locations') }}        as location_count,
    latest.country,
    latest.work_mode,
    latest.employment_type,
    latest.experience_min_years,
    latest.experience_max_years,
    latest.salary_min,
    latest.salary_max,
    latest.salary_currency,
    latest.salary_period,
    latest.salary_text,
    latest.description,
    latest.description is not null                     as has_description,
    latest.skills,
    {{ json_array_join('latest.skills') }}             as skills_text,
    latest.posted_at,
    latest.attributes,
    latest._record_hash                                as content_hash,
    history.first_scraped_at,
    history.last_scraped_at,
    history.observations,
    history.content_versions
from latest
inner join history using (job_key)
