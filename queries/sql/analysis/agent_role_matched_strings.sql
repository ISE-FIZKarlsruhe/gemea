-- agent_role_matched_strings: per role_string of config/transform/lookup_agent_role.csv, how many ProvidedCHO
-- creator / contributor values carry it as a "( … )" part, by property and resource kind, with one example obj_id,
-- for the behavioural spec of GeMeA sprint-01 draft 15 (gemea #19). Same value, part and resource rules as
-- agent_role_values.sql. Run from the repo root. lookup_rows: the lookup rows of the string (kind/option/level/
-- rda_member/hub_fallback/mocho_version, ';'-joined), so conditional and on-hold rows are visible.
WITH lk AS (
    SELECT role_string,
           string_agg(kind || '/' || option || '/' || coalesce(level, '') || '/' || coalesce(rda_member, '') || '/'
                      || coalesce(hub_fallback, '') || '/' || mocho_version
                      || CASE WHEN condition IS NULL THEN '' ELSE '/cond' END, ';' ORDER BY option) AS lookup_rows
    FROM read_csv('config/transform/lookup_agent_role.csv', header = true, all_varchar = true)
    GROUP BY role_string
),
v AS (
    SELECT sector, obj_id, property, label,
           CASE WHEN target_uri IS NULL OR trim(target_uri) = '' THEN 'literal'
                WHEN regexp_matches(trim(target_uri), '^https?://d-nb\.info/gnd/?$') THEN 'bare_prefix'
                WHEN regexp_matches(trim(target_uri), '^https?://d-nb\.info/gnd/[0-9]+[0-9Xx]?(-[0-9Xx])?/?$')
                  OR regexp_matches(trim(target_uri),
                       '^https?://www\.deutsche-digitale-bibliothek\.de/organization/[A-Z2-7]{32}/?$') THEN 'iri'
                ELSE 'other' END AS resource
    FROM statements
    WHERE class = 'ProvidedCHO' AND property IN ('creator', 'contributor')
      AND label IS NOT NULL AND trim(label) <> ''
),
parts AS (
    SELECT sector, obj_id, property, resource, trim(p) AS part
    FROM (SELECT *, unnest(regexp_extract_all(label, '\(([^()]*)\)', 1)) AS p FROM v)
)
SELECT p.part AS role_string, lk.lookup_rows, p.property, p.resource,
       count(*) AS n_values, count(DISTINCT p.obj_id) AS n_records,
       string_agg(DISTINCT p.sector::varchar, ',' ORDER BY p.sector::varchar) AS sectors,
       min(p.obj_id) AS example_obj_id
FROM parts p JOIN lk ON lk.role_string = p.part
GROUP BY ALL
ORDER BY role_string, property, resource;
