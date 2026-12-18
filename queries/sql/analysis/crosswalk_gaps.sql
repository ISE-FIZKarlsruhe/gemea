-- crosswalk_gaps: crosswalk rows vs. what the statements contain.
-- Part 1, one row per crosswalk link: seen (with counts), never seen, or not extracted (ddbObject).
-- Part 2, link paths missing from the crosswalk: statement paths whose values point to a node or URI
-- (value_kind <> 'literal') and that have no crosswalk row; listed, not dropped.
WITH seen AS (
    SELECT sector, json_path, count(*) AS n_values, count(DISTINCT obj_id) AS n_objects
    FROM statements
    GROUP BY ALL
),
links AS (
    SELECT sector, json_path, class, property, count(*) AS n_values, count(DISTINCT obj_id) AS n_objects
    FROM statements
    WHERE value_kind <> 'literal'
    GROUP BY ALL
)
SELECT 'crosswalk_row' AS side, s.sector, c.path_key AS json_path, c.source_class AS class, c.property,
       c.link_kind, c.parallel_group,
       CASE WHEN c.path_key LIKE 'ddbObject.%' THEN 'not extracted'
            WHEN s.json_path IS NULL THEN 'never seen'
            ELSE 'seen' END AS status,
       coalesce(s.n_values, 0) AS n_values, coalesce(s.n_objects, 0) AS n_objects
FROM crosswalk c
LEFT JOIN seen s ON s.json_path = c.path_key
UNION ALL
SELECT 'missing_in_crosswalk' AS side, l.sector, l.json_path, l.class, l.property,
       NULL AS link_kind, NULL AS parallel_group, 'not in crosswalk' AS status, l.n_values, l.n_objects
FROM links l
WHERE l.json_path NOT IN (SELECT path_key FROM crosswalk)
ORDER BY side, sector NULLS FIRST, json_path
