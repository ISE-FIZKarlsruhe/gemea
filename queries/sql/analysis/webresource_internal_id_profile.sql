-- webresource_internal_id_profile: properties of WebResource nodes by kind of `about` (internal ID of CORTEX-25 internal
-- IDs instead of URIs vs. URI): per property and value kind, values, nodes and records; plus the rows that link to
-- WebResources (any class, any property) by value kind. Settles which WebResources have no URL and what points to them.
-- Run with --root data/analysis_goethe_faust (or data/analysis).
WITH props AS (
    SELECT 'webresource_property' AS part,
           CASE WHEN node_uri LIKE 'http://%' OR node_uri LIKE 'https://%' THEN 'uri' ELSE 'internal' END AS about_kind,
           'WebResource' AS class, property, value_kind,
           count(*) AS n_values, count(DISTINCT node_uri) AS n_ids, count(DISTINCT obj_id) AS n_records
    FROM statements WHERE class = 'WebResource' GROUP BY ALL
),
links AS (
    SELECT 'link_to_webresource' AS part,
           CASE WHEN value_kind = 'node_int' THEN 'internal' ELSE 'uri' END AS about_kind,
           class::VARCHAR AS class, property, value_kind,
           count(*) AS n_values, count(DISTINCT target_uri) AS n_ids, count(DISTINCT obj_id) AS n_records
    FROM statements WHERE target_class = 'WebResource' GROUP BY ALL
)
SELECT * FROM props UNION ALL SELECT * FROM links
ORDER BY part DESC, about_kind, n_values DESC
