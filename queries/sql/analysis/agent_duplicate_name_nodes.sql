-- agent_duplicate_name_nodes: records in which one name string (Agent prefLabel, exact, trimmed) occurs on more than
-- one internal Agent node (node_uri not a URI, i.e. no GND or other identifier), per sector and in total (sector 0).
-- Example: FUQFJPMXKX6TK22XECS2E26N7CBNQMKO (sector 5), "Deutsche Grammophon Gesellschaft" on nodes 44MLMDIU... and
-- FNWYN4KA... in one event. Columns: records with such a name, of them records where two such nodes sit in the same
-- event (wasPresentAt), name groups, surplus nodes (nodes minus groups), all records, share, one example record.
-- Exact strings only; agent_path_checks (DDBEDM-15) uses a looser name key over all Agent nodes.
-- Run from the gemea folder with --root data/analysis.
WITH internal AS (
    SELECT sector::INTEGER AS sector, obj_id, node_uri, trim(label) AS name
    FROM statements
    WHERE class = 'Agent' AND property = 'prefLabel' AND nullif(trim(label), '') IS NOT NULL
      AND node_uri NOT LIKE 'http%' AND node_uri NOT LIKE 'urn:%'
),
groups AS (
    SELECT sector, obj_id, name, count(DISTINCT node_uri) AS n_nodes, list(DISTINCT node_uri) AS nodes
    FROM internal GROUP BY ALL HAVING count(DISTINCT node_uri) > 1
),
same_event AS (
    SELECT DISTINCT g.sector, g.obj_id
    FROM groups g
    JOIN statements w ON w.obj_id = g.obj_id AND w.sector::INTEGER = g.sector
     AND w.class = 'Agent' AND w.property = 'wasPresentAt' AND list_contains(g.nodes, w.node_uri)
    GROUP BY g.sector, g.obj_id, g.name, w.target_uri
    HAVING count(DISTINCT w.node_uri) > 1
),
per AS (
    SELECT g.sector, count(DISTINCT g.obj_id) AS n_records_dup, count(*) AS n_name_groups,
           sum(g.n_nodes) - count(*) AS n_surplus_nodes, min(g.obj_id) AS example_obj_id
    FROM groups g GROUP BY g.sector
),
tot AS (
    SELECT 0 AS sector, sum(n_records_dup) AS n_records_dup, sum(n_name_groups) AS n_name_groups,
           sum(n_surplus_nodes) AS n_surplus_nodes, min(example_obj_id) AS example_obj_id FROM per
),
se AS (
    SELECT sector, count(*) AS n_records_same_event FROM same_event GROUP BY sector
    UNION ALL SELECT 0, count(*) FROM same_event
),
size AS (
    SELECT sector::INTEGER AS sector, count(*) AS n_records FROM objects GROUP BY ALL
    UNION ALL SELECT 0, count(*) FROM objects
)
SELECT s.sector, coalesce(l.sector_label, 'All sectors') AS sector_label,
       coalesce(p.n_records_dup, 0) AS n_records_dup, coalesce(se.n_records_same_event, 0) AS n_records_same_event,
       coalesce(p.n_name_groups, 0) AS n_name_groups, coalesce(p.n_surplus_nodes, 0) AS n_surplus_nodes,
       s.n_records, round(100.0 * coalesce(p.n_records_dup, 0) / s.n_records, 3) AS pct_records_dup, p.example_obj_id
FROM size s
LEFT JOIN (SELECT * FROM per UNION ALL SELECT * FROM tot) p USING (sector)
LEFT JOIN se USING (sector)
LEFT JOIN sector_labels l USING (sector)
ORDER BY s.sector;
