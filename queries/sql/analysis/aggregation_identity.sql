-- aggregation_identity: how the ore:Aggregation node of a record is identified and linked. Part `about`: Aggregation
-- nodes by kind of `about` (internal ID of CORTEX-25 internal IDs instead of URIs, or the URI base), with records,
-- distinct IDs, aggregatedCHO equal to the record's ProvidedCHO, and an example. Part `per_record`: records by number
-- of Aggregation nodes. Part `inbound`: rows in any class whose target is an Aggregation ID. Part `property`: the
-- Aggregation's properties by value kind and target class.
-- Run with --root data/analysis_goethe_faust (or data/analysis).
WITH agg AS (
    SELECT DISTINCT obj_id, node_uri FROM statements WHERE class = 'Aggregation'
),
cho AS (
    SELECT DISTINCT obj_id, node_uri AS cho_uri FROM statements WHERE class = 'ProvidedCHO'
),
acho AS (
    SELECT DISTINCT obj_id, node_uri, target_uri FROM statements WHERE class = 'Aggregation' AND property = 'aggregatedCHO'
),
about AS (
    SELECT 'about' AS part,
           CASE WHEN a.node_uri LIKE 'http%' THEN regexp_extract(a.node_uri, '^(https?://[^/]+/[^/]+/)') ELSE 'internal' END AS kind,
           NULL AS value_kind, NULL AS target_class,
           count(*) AS n, count(DISTINCT a.obj_id) AS n_records, count(DISTINCT a.node_uri) AS n_ids,
           count(*) FILTER (WHERE x.target_uri = c.cho_uri) AS aggregatedcho_is_record_cho,
           count(*) FILTER (WHERE a.node_uri = a.obj_id) AS about_equals_obj_id,
           any_value(a.node_uri) AS example
    FROM agg a LEFT JOIN acho x USING (obj_id, node_uri) LEFT JOIN cho c USING (obj_id)
    GROUP BY ALL
),
per_record AS (
    SELECT 'per_record' AS part, n_agg::VARCHAR AS kind, NULL, NULL,
           count(*) AS n, count(*) AS n_records, NULL, NULL, NULL, NULL
    FROM (SELECT o.obj_id, count(a.node_uri) AS n_agg FROM objects o LEFT JOIN agg a USING (obj_id) GROUP BY ALL)
    GROUP BY ALL
),
inbound AS (
    SELECT 'inbound' AS part, s.class::VARCHAR || '.' || s.property AS kind, s.value_kind, s.target_class,
           count(*) AS n, count(DISTINCT s.obj_id), NULL, NULL, NULL, NULL
    FROM statements s JOIN (SELECT DISTINCT node_uri FROM agg) g ON s.target_uri = g.node_uri
    GROUP BY ALL
),
props AS (
    SELECT 'property' AS part, property AS kind, value_kind, target_class,
           count(*) AS n, count(DISTINCT obj_id), count(DISTINCT coalesce(target_uri, label)), NULL, NULL,
           any_value(coalesce(target_uri, label))
    FROM statements WHERE class = 'Aggregation' GROUP BY ALL
)
SELECT * FROM about UNION ALL SELECT * FROM per_record UNION ALL SELECT * FROM inbound UNION ALL SELECT * FROM props
ORDER BY part, n DESC
