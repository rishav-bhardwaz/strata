-- The same job is often listed on several sources (LinkedIn, Naukri and the
-- employer's own Greenhouse board). A fingerprint of normalised title,
-- company and primary location groups those listings into one posting.
-- Deliberately conservative: a wrong merge hides a real job, a missed merge
-- only shows a duplicate.

with postings as (

    select * from {{ ref('stg_jobs__postings') }}

),

normalised as (

    select
        *,
        {{ normalize_text('title') }}            as title_norm,
        {{ normalize_text('company') }}          as company_norm,
        {{ normalize_text('primary_location') }} as location_norm
    from postings

)

select
    *,
    {{ hash_key(['title_norm', 'company_norm', 'location_norm']) }} as posting_id,
    {{ hash_key(['company_norm']) }}                               as company_id,
    -- Prefer the employer's own system, then any page with structured data, then boards.
    case source_family when 'ats' then 0 when 'web' then 1 else 2 end as source_preference
from normalised
where title_norm is not null
