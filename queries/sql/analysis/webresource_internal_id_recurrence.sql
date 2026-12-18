-- webresource_internal_id_recurrence: whether an internal WebResource ID (CORTEX-25 internal IDs instead of URIs) that
-- recurs across records names one resource. Groups internal IDs by the Aggregation properties that point to them
-- (isShownAt, isShownBy, object, hasView), media type (dc:type of the WebResource) and recurrence; per group: IDs,
-- nodes, largest records per ID, largest providers per ID, and IDs whose property-value set (all properties and
-- values of the node, sorted) is the same in every record. Also counts value sets shared by several IDs.
-- Run with --root data/analysis_goethe_faust (or data/analysis).
WITH w AS (
    SELECT obj_id, node_uri,
           string_agg(property || '=' || coalesce(target_uri, label, ''), ' | '
                      ORDER BY property, coalesce(target_uri, label, '')) AS value_set
    FROM statements
    WHERE class = 'WebResource' AND NOT (node_uri LIKE 'http://%' OR node_uri LIKE 'https://%')
    GROUP BY ALL
),
per_id AS (
    SELECT node_uri, count(*) AS n_records, count(DISTINCT value_set) AS n_value_sets FROM w GROUP BY ALL
),
linked_by AS (
    SELECT target_uri AS node_uri, string_agg(DISTINCT property, '|' ORDER BY property) AS linked_by
    FROM statements
    WHERE class = 'Aggregation' AND value_kind = 'node_int' AND target_class = 'WebResource'
    GROUP BY ALL
),
media AS (
    SELECT node_uri, string_agg(DISTINCT replace(target_uri, 'http://ddb.vocnet.org/medientyp/', ''), '|') AS mediatype
    FROM statements
    WHERE class = 'WebResource' AND property = 'type' AND NOT (node_uri LIKE 'http://%' OR node_uri LIKE 'https://%')
    GROUP BY ALL
),
prov AS (
    SELECT w.node_uri, count(DISTINCT o.provider_id) AS n_providers, count(DISTINCT o.dataset_id) AS n_datasets
    FROM w JOIN objects o USING (obj_id) GROUP BY ALL
)
SELECT coalesce(linked_by, '(none)') AS linked_by, coalesce(mediatype, '(none)') AS mediatype,
       n_records > 1 AS recurring,
       count(*) AS ids, sum(n_records) AS nodes, max(n_records) AS max_records_per_id,
       max(n_providers) AS max_providers_per_id, max(n_datasets) AS max_datasets_per_id,
       count(*) FILTER (WHERE n_value_sets = 1) AS ids_one_value_set, max(n_value_sets) AS max_value_sets_per_id
FROM per_id LEFT JOIN linked_by USING (node_uri) LEFT JOIN media USING (node_uri) JOIN prov USING (node_uri)
GROUP BY ALL ORDER BY nodes DESC
