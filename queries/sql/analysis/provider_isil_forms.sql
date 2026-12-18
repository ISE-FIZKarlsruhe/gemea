-- What form do the providers' ISIL values take (provider-info.provider-isil)?
-- Classifies each distinct (sector, provider, value) as a ZDB organisation IRI, another IRI, a bare
-- ISIL code, or other, and extracts the code the transform would write as dbo:isil (sprint-01 draft 31).
-- One row per form and sector, with an example.
with v as (
    select sector, provider_id, trim(value) as value
    from providers
    where json_path = 'provider-info.provider-isil' and value is not null and trim(value) <> ''
),
c as (
    select *,
        case
            when regexp_matches(value, '^https?://ld\.zdb-services\.de/resource/organisations/[^/]+$') then 'zdb_iri'
            when regexp_matches(value, '^https?://') then 'other_iri'
            when regexp_matches(value, '^[A-Za-z]{1,4}-[A-Za-z0-9:/-]+$') then 'bare_code'
            else 'other'
        end as form,
        regexp_extract(value, '[^/]+$') as code
    from v
)
select form, sector, count(*) as n_providers, count(distinct value) as n_values,
       min(value) as example_value, min(code) as example_code
from c
group by form, sector
order by form, sector;
