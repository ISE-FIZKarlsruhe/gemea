-- agent_path_checks: per sector, how records name their agents, for DDBEDM-14 parallel paths and
-- agent-role group of
-- ddbedm-crosswalk.md section 3 and section 5).
-- Paths: shortcut = CHO creator / contributor (literal or Agent node); canonical = hasMet -> Event ->
-- P11_had_participant -> Agent node.
-- Categories per record: only_shortcut, only_canonical, both_agree (at least one agent name key on both
-- paths), both_conflict (both paths, no shared name key). dup_agent_records: records with two or more
-- Agent nodes sharing one name key (DDBEDM-15).
-- Name key: parenthesised parts (roles, life dates) dropped, then lower-case letter/digit tokens, sorted ("Goethe, Johann Wolfgang von" = "Johann Wolfgang von
-- Goethe"). Not GND identity; a proposal to check (2026-11-28). Denominator: all records of the sector.
WITH agent_names AS (
    SELECT sector, obj_id, node_uri, min(label) AS label
    FROM statements WHERE class = 'Agent' AND property = 'prefLabel' AND label IS NOT NULL
    GROUP BY ALL
),
path_names AS (
    SELECT s.sector, s.obj_id, 's' AS path, coalesce(a.label, s.label) AS nm
    FROM statements s LEFT JOIN agent_names a ON a.obj_id = s.obj_id AND a.node_uri = s.target_uri
    WHERE s.class = 'ProvidedCHO' AND s.property IN ('creator', 'contributor')
    UNION ALL
    SELECT s.sector, s.obj_id, 'c', a.label
    FROM statements s JOIN agent_names a ON a.obj_id = s.obj_id AND a.node_uri = s.target_uri
    WHERE s.class = 'Event' AND s.property = 'P11_had_participant'
),
path_keys AS (
    SELECT DISTINCT sector, obj_id, path,
           array_to_string(list_sort(list_filter(
               string_split(regexp_replace(regexp_replace(lower(nm), '\([^)]*\)', ' ', 'g'), '[^\p{L}\p{N}]+', ' ', 'g'), ' '), x -> x <> '')), ' ') AS k
    FROM path_names WHERE nm IS NOT NULL
),
shared AS (
    SELECT DISTINCT s.sector, s.obj_id
    FROM path_keys s JOIN path_keys c ON c.obj_id = s.obj_id AND c.k = s.k AND c.path = 'c'
    WHERE s.path = 's' AND s.k <> ''
),
per_record AS (
    SELECT sector, obj_id, bool_or(path = 's') AS has_s, bool_or(path = 'c') AS has_c
    FROM path_keys GROUP BY ALL
),
categorised AS (
    SELECT r.sector, r.obj_id,
           CASE WHEN r.has_s AND NOT r.has_c THEN 'only_shortcut'
                WHEN r.has_c AND NOT r.has_s THEN 'only_canonical'
                WHEN sh.obj_id IS NOT NULL THEN 'both_agree'
                ELSE 'both_conflict' END AS category
    FROM per_record r LEFT JOIN shared sh USING (sector, obj_id)
),
dup AS (
    SELECT DISTINCT sector, obj_id
    FROM (
        SELECT sector, obj_id,
               array_to_string(list_sort(list_filter(
                   string_split(regexp_replace(regexp_replace(lower(label), '\([^)]*\)', ' ', 'g'), '[^\p{L}\p{N}]+', ' ', 'g'), ' '), x -> x <> '')), ' ') AS k,
               node_uri
        FROM agent_names
    )
    WHERE k <> ''
    GROUP BY sector, obj_id, k HAVING count(DISTINCT node_uri) > 1
),
sizes AS (SELECT sector, count(*) AS n_records FROM objects GROUP BY ALL),
counts AS (
    SELECT sector, category AS measure, count(*) AS n_records_affected FROM categorised GROUP BY ALL
    UNION ALL
    SELECT sector, 'dup_agent_records', count(*) FROM dup GROUP BY ALL
)
SELECT c.sector,
       CASE WHEN c.measure = 'dup_agent_records' THEN 'DDBEDM-15' ELSE 'DDBEDM-14' END AS defect,
       c.measure, c.n_records_affected, z.n_records,
       round(100.0 * c.n_records_affected / z.n_records, 2) AS pct_records
FROM counts c JOIN sizes z USING (sector)
ORDER BY c.sector, defect, c.measure
