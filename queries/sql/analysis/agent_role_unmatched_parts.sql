-- agent_role_unmatched_parts: the non-date "( … )" parts of ProvidedCHO creator / contributor labels that are not a
-- role_string of config/transform/lookup_agent_role.csv, with values, records, sectors and one example obj_id, for
-- the behavioural spec of GeMeA sprint-01 draft 15 (gemea #19). Same value and part rules as agent_role_values.sql.
-- Run from the repo root. Top 100 by values.
WITH lk AS (
    SELECT DISTINCT role_string
    FROM read_csv('config/transform/lookup_agent_role.csv', header = true, all_varchar = true)
),
parts AS (
    SELECT sector, obj_id, trim(p) AS part
    FROM (SELECT sector, obj_id, unnest(regexp_extract_all(label, '\(([^()]*)\)', 1)) AS p
          FROM statements
          WHERE class = 'ProvidedCHO' AND property IN ('creator', 'contributor') AND label IS NOT NULL)
    WHERE trim(p) <> '' AND NOT regexp_matches(lower(trim(p)), '^(ca\.?\s*)?[0-9][0-9 ?./\-–]*$')
)
SELECT part, count(*) AS n_values, count(DISTINCT obj_id) AS n_records,
       string_agg(DISTINCT sector::varchar, ',' ORDER BY sector::varchar) AS sectors, min(obj_id) AS example_obj_id
FROM parts p ANTI JOIN lk ON lk.role_string = p.part
GROUP BY part
ORDER BY n_values DESC, part
LIMIT 100;
