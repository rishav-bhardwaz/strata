with postings as (

    select * from {{ ref('mart_jobs__postings') }}

)

select
    company_id,
    min(company)                                          as company_name,
    count(*)                                              as postings,
    sum(case when is_active then 1 else 0 end)            as active_postings,
    min(first_seen_at)                                    as first_seen_at,
    max(last_seen_at)                                     as last_seen_at
from postings
where company is not null
group by company_id
