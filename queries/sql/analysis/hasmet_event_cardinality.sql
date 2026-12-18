-- hasmet_event_cardinality: per sector, records with at least one Event node by the number of ProvidedCHO hasMet values
-- and the number of Event nodes (both capped at 5, '5+'), with the records among them that have DDBEDM-10 unlinked
-- Events (Event node that no hasMet of the record points to; rule of ddb_issue_counts.sql). Tests whether unlinked
-- Events in the sector dumps come from records whose CHO holds only one hasMet although they have several Events,
-- i.e. whether the dump export keeps one of several hasMet values (record 22S7VIR4LU7G2TY2GKYUUS4IXBRC7L5I: one
-- hasMet in s6.sqlite, two in the API download, same revision and mapping version). Run with the default --root.
WITH ev AS (
    SELECT sector, obj_id, node_uri FROM statements
    WHERE class = 'Event' AND node_uri IS NOT NULL
    GROUP BY ALL
),
met AS (
    SELECT sector, obj_id, target_uri FROM statements
    WHERE class = 'ProvidedCHO' AND property = 'hasMet' AND target_uri IS NOT NULL
),
per_record AS (
    SELECT e.sector, e.obj_id,
           count(DISTINCT e.node_uri) AS n_events,
           (SELECT count(*) FROM met m WHERE m.sector = e.sector AND m.obj_id = e.obj_id) AS n_hasmet,
           count(DISTINCT e.node_uri) FILTER (WHERE NOT EXISTS (
               SELECT 1 FROM met m WHERE m.sector = e.sector AND m.obj_id = e.obj_id AND m.target_uri = e.node_uri
           )) AS n_unlinked
    FROM ev e
    GROUP BY ALL
)
SELECT sector,
       CASE WHEN n_hasmet >= 5 THEN '5+' ELSE n_hasmet::VARCHAR END AS hasmet_values,
       CASE WHEN n_events >= 5 THEN '5+' ELSE n_events::VARCHAR END AS event_nodes,
       count(*) AS n_records,
       count(*) FILTER (WHERE n_unlinked > 0) AS n_records_unlinked,
       sum(n_unlinked) AS n_unlinked_events,
       min(obj_id) FILTER (WHERE n_unlinked > 0) AS example_obj
FROM per_record
GROUP BY ALL
ORDER BY sector, hasmet_values, event_nodes
