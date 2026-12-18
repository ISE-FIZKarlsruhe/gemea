-- webresource_internal_id_top: the 25 internal WebResource IDs (CORTEX-25 internal IDs instead of URIs) found in most
-- records, with the linking Aggregation properties, the number of distinct property-value sets across records, the
-- value set, providers and datasets. Example IDs for webresource_internal_id_recurrence.
-- Run with --root data/analysis_goethe_faust (or data/analysis).
WITH w AS (
    SELECT obj_id, node_uri,
           string_agg(property || '=' || coalesce(target_uri, label, ''), ' | '
                      ORDER BY property, coalesce(target_uri, label, '')) AS value_set
    FROM statements
    WHERE class = 'WebResource' AND NOT (node_uri LIKE 'http://%' OR node_uri LIKE 'https://%')
    GROUP BY ALL
),
linked_by AS (
    SELECT target_uri AS node_uri, string_agg(DISTINCT property, '|' ORDER BY property) AS linked_by
    FROM statements
    WHERE class = 'Aggregation' AND value_kind = 'node_int' AND target_class = 'WebResource'
    GROUP BY ALL
)
SELECT w.node_uri AS webresource_id, count(*) AS n_records, any_value(linked_by) AS linked_by,
       count(DISTINCT value_set) AS n_value_sets, any_value(value_set) AS value_set,
       count(DISTINCT o.provider_id) AS n_providers, any_value(o.provider_id) AS provider_id,
       count(DISTINCT o.dataset_id) AS n_datasets, any_value(o.dataset_label) AS dataset_label_example
FROM w JOIN objects o USING (obj_id) LEFT JOIN linked_by USING (node_uri)
GROUP BY w.node_uri ORDER BY n_records DESC LIMIT 25
