-- internal_id_reuse: whether the internal (non-URI) node IDs of CORTEX-25 internal IDs instead of URIs are local to one
-- record or recur across records, per class: internal-ID nodes, distinct IDs, IDs found in 2 or more records, and the
-- largest number of records one ID occurs in. A recurring ID means the export assigns the same ID to nodes of different
-- records (e.g. one Event ID in thousands of records), so the IDs are not record-local, but still not URIs.
-- Run with --root data/analysis or --root data/analysis_goethe_faust.
WITH n AS (
    SELECT DISTINCT class::VARCHAR AS class, obj_id, node_uri FROM statements
    WHERE node_uri IS NOT NULL
      AND NOT (node_uri LIKE 'http://%' OR node_uri LIKE 'https://%' OR node_uri LIKE 'urn:%')
),
c AS (SELECT class, node_uri, count(*) AS n_records FROM n GROUP BY ALL)
SELECT class,
       sum(n_records) AS internal_id_nodes,
       count(*) AS distinct_ids,
       count(*) FILTER (WHERE n_records > 1) AS ids_in_2plus_records,
       round(count(*) FILTER (WHERE n_records > 1) / count(*)::DOUBLE, 4) AS share_ids_in_2plus_records,
       sum(n_records) FILTER (WHERE n_records > 1) AS nodes_with_recurring_id,
       max(n_records) AS max_records_per_id,
       arg_max(node_uri, n_records) AS most_recurring_id
FROM c GROUP BY ALL ORDER BY internal_id_nodes DESC
