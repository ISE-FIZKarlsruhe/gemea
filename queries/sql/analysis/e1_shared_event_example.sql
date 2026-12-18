-- e1_shared_event_example: publication event nodes that records share while only some of them place the event in
-- Leipzig, to check the CQ08-0017 over-count by hand. In the KG the shared node
-- carries Leipzig for all its records; in the Parquet only the records that say so. Sector 2 (the 330,685 of 331,480).
-- One row per event node_uri: records sharing it, records with Leipzig in their own event, records without, an
-- example record of each kind.
WITH ev AS (
    SELECT DISTINCT obj_id, node_uri
    FROM statements
    WHERE sector = 2 AND class = 'Event' AND property = 'hasType'
      AND target_uri IN ('http://terminology.lido-schema.org/eventType/publication',
                         'http://terminology.lido-schema.org/lido00228')
),
lz AS (
    SELECT DISTINCT obj_id, node_uri
    FROM statements
    WHERE sector = 2 AND class = 'Event' AND property = 'happenedAt' AND label ILIKE 'Leipzig'
),
per_node AS (
    SELECT ev.node_uri, ev.obj_id, lz.obj_id IS NOT NULL AS own_leipzig
    FROM ev LEFT JOIN lz USING (obj_id, node_uri)
)
SELECT node_uri,
       count(*)                                         AS records,
       count(*) FILTER (WHERE own_leipzig)              AS with_leipzig,
       count(*) FILTER (WHERE NOT own_leipzig)          AS without_leipzig,
       min(obj_id) FILTER (WHERE own_leipzig)           AS example_with,
       min(obj_id) FILTER (WHERE NOT own_leipzig)       AS example_without
FROM per_node
GROUP BY node_uri
HAVING count(*) FILTER (WHERE own_leipzig) > 0 AND count(*) FILTER (WHERE NOT own_leipzig) > 0
ORDER BY without_leipzig DESC
LIMIT 10;
