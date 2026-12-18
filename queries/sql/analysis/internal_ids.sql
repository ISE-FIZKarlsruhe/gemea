-- internal_ids: CORTEX-25 internal IDs instead of URIs. Nodes of edm.RDF whose identifier (`about`, node_uri) is a
-- record-local id, not a URI (not http://, https:// or urn:), and the links that point to such a node
-- (statements.value_kind = 'node_int'), per sector and class, with all-sector (sector 0) and all-class ('(all)') totals.
-- Zaveri metric: IN1 use of self-descriptive formats, "identifying objects and terms used to define these objects
-- with globally unique identifiers" (Table 5, p. 82).
-- quality-formulas.md.
--   hit (n_values) = node (obj_id, class, node_uri) with a non-URI node_uri; record affected = record with >= 1 hit
--   n_links_node_int = values of any class whose target is an internal-id node of the same record
-- Limits: a node with no property besides `about` leaves no statements row and is not seen (as for DDBEDM-10);
-- node_uri NULL is not counted. Run with --root data/analysis or --root data/analysis_goethe_faust.
WITH nodes AS (
    -- partition columns cast to plain types: unioning them with literal totals trips a DuckDB statistics assertion
    SELECT DISTINCT sector::INTEGER AS sector, class::VARCHAR AS class, obj_id, node_uri FROM statements
    WHERE node_uri IS NOT NULL
      AND NOT (node_uri LIKE 'http://%' OR node_uri LIKE 'https://%' OR node_uri LIKE 'urn:%')
),
links AS (
    SELECT sector::INTEGER AS sector, target_class::VARCHAR AS class, count(*) AS n_links FROM statements
    WHERE value_kind = 'node_int' GROUP BY ALL
),
by_class AS (
    SELECT sector, class, count(DISTINCT obj_id) AS n_records_affected, count(*) AS n_values, min(obj_id) AS example_obj
    FROM nodes GROUP BY ALL
),
by_sector AS (
    SELECT sector, '(all)' AS class, count(DISTINCT obj_id) AS n_records_affected, count(*) AS n_values, min(obj_id) AS example_obj
    FROM nodes GROUP BY ALL
),
all_class AS (
    SELECT 0 AS sector, class, count(DISTINCT obj_id) AS n_records_affected, count(*) AS n_values, min(obj_id) AS example_obj
    FROM nodes GROUP BY ALL
),
grand AS (
    SELECT 0 AS sector, '(all)' AS class, count(DISTINCT obj_id) AS n_records_affected, count(*) AS n_values, min(obj_id) AS example_obj
    FROM nodes
),
size AS (
    SELECT sector::INTEGER AS sector, count(*) AS n_records FROM objects GROUP BY ALL
    UNION ALL SELECT 0, count(*) FROM objects
),
link_tot AS (
    SELECT sector, class, n_links FROM links
    UNION ALL SELECT sector, '(all)', sum(n_links) FROM links GROUP BY sector
    UNION ALL SELECT 0, class, sum(n_links) FROM links GROUP BY class
    UNION ALL SELECT 0, '(all)', sum(n_links) FROM links
),
rows AS (
    SELECT * FROM by_class UNION ALL SELECT * FROM by_sector UNION ALL SELECT * FROM all_class UNION ALL SELECT * FROM grand
)
SELECT 'CORTEX-25' AS defect, 'internal IDs instead of URIs' AS label, r.sector, r.class,
       r.n_records_affected, s.n_records, round(100.0 * r.n_records_affected / s.n_records, 2) AS pct_records,
       r.n_values AS n_internal_nodes, coalesce(l.n_links, 0) AS n_links_node_int, r.example_obj
FROM rows r JOIN size s USING (sector)
LEFT JOIN link_tot l ON l.sector = r.sector AND l.class = r.class
ORDER BY r.sector, r.class = '(all)' DESC, r.n_values DESC
