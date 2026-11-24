-- Singular test: the contract forbids min > max, so the warehouse must never contain it.
select job_key
from {{ ref('stg_jobs__postings') }}
where salary_min > salary_max
   or experience_min_years > experience_max_years
