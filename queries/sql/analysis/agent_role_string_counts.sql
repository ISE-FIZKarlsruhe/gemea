-- agent_role_string_counts: how many distinct parenthesised non-date strings the agent names on the
-- shortcut path (ProvidedCHO creator / contributor) carry, over the whole Parquet, by record-count band,
-- as the denominator for the role -> RDA table of mocho freeze item edm:Agent (agent-role-matrix, 2026-11-29).
-- Same parsing as agent_role_by_string.sql: each "(...)" part is one string; date-like parts dropped.
-- n_records = records with the string, summed over sectors (a string in two sectors counts once per record).
-- The strings are not classified here: role, activity, place and qualifier are mixed.
WITH agent_names AS (
    SELECT obj_id, node_uri, min(label) AS label
    FROM statements WHERE class = 'Agent' AND property = 'prefLabel' AND label IS NOT NULL
    GROUP BY ALL
),
shortcut_names AS (
    SELECT s.obj_id, coalesce(a.label, s.label) AS nm
    FROM statements s LEFT JOIN agent_names a ON a.obj_id = s.obj_id AND a.node_uri = s.target_uri
    WHERE s.class = 'ProvidedCHO' AND s.property IN ('creator', 'contributor')
),
parts AS (
    SELECT obj_id, trim(p) AS part
    FROM (SELECT obj_id, unnest(regexp_extract_all(nm, '\(([^()]*)\)', 1)) AS p
          FROM shortcut_names WHERE nm LIKE '%(%)%')
    WHERE trim(p) <> ''
      AND NOT regexp_matches(lower(trim(p)), '^(ca\.?\s*)?[0-9][0-9 ?./\-–]*$')
),
per_string AS (
    SELECT part, count(DISTINCT obj_id) AS n_records FROM parts GROUP BY ALL
)
SELECT band, count(*) AS n_strings, sum(n_records) AS n_records
FROM (SELECT n_records,
             CASE WHEN n_records >= 10000 THEN '1: >= 10000'
                  WHEN n_records >= 1000 THEN '2: 1000-9999'
                  WHEN n_records >= 100 THEN '3: 100-999'
                  WHEN n_records >= 10 THEN '4: 10-99'
                  ELSE '5: 1-9' END AS band
      FROM per_string)
GROUP BY ROLLUP (band)
ORDER BY band NULLS LAST
